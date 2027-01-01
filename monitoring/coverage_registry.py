"""Persistent DuckDB-backed Data Coverage Registry, Checkpoints, and Per-Domain Gates."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import duckdb
from pydantic import BaseModel, Field

PartitionStatus = Literal[
    "PENDING",
    "NOT_PUBLISHED",
    "FAILED",
    "TRUNCATED",
    "EXTRACTED_UNVERIFIED",
    "VERIFIED",
]

DomainName = Literal[
    "maritime",
    "commodity",
    "trade_hs2",
    "trade_hs4_energy",
    "trade_hs4",
    "trade_hs6",
    "trade_annual",
    "reference",
]

LEGACY_STATUS_MAP: dict[str, PartitionStatus] = {
    "pending": "PENDING",
    "empty": "NOT_PUBLISHED",
    "failed": "FAILED",
    "truncated_api_limit": "TRUNCATED",
    "complete": "VERIFIED",
}


REFRESH_FAILED_PREFIX = "Refresh failed: "


def infer_domain(source_name: str, aggr_level: int | None = None) -> DomainName:
    if source_name == "comtrade":
        if aggr_level == 2:
            return "trade_hs2"
        if aggr_level == 4:
            return "trade_hs4"
        if aggr_level == 6:
            return "trade_hs6"
        return "trade_hs2"
    if source_name == "comtrade_annual":
        return "trade_annual"
    if source_name == "world_bank":
        return "commodity"
    if source_name.startswith("portwatch"):
        return "maritime"
    return "reference"


class PartitionCoverage(BaseModel):
    source_name: str
    partition_key: str
    domain: DomainName | None = None
    reporter_code: str | None = None
    period: str | None = None
    flow_code: str | None = None
    aggr_level: int | None = None
    cmd_scope: str | None = None
    upstream_expected_rows: int | None = None
    extracted_rows: int = 0
    unique_record_hashes: int = 0
    quarantined_rows: int = 0
    api_limit_hit: bool = False
    status: PartitionStatus = "PENDING"
    batch_id: str = ""
    file_path: str = ""
    file_checksum: str = ""
    source_field_count: int = 0
    error_message: str | None = None
    updated_at_utc: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class CoverageRegistry:
    """Persistent registry of extraction completeness, checkpoints, and per-domain gates."""

    def __init__(
        self,
        db_path: Path | str = Path("data/warehouse/coverage_registry.duckdb"),
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(str(self.db_path))

    def _init_schema(self) -> None:
        with self._connect() as con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS coverage_partitions (
                    source_name VARCHAR NOT NULL,
                    partition_key VARCHAR NOT NULL,
                    domain VARCHAR,
                    reporter_code VARCHAR,
                    period VARCHAR,
                    flow_code VARCHAR,
                    aggr_level INTEGER,
                    cmd_scope VARCHAR,
                    upstream_expected_rows BIGINT,
                    extracted_rows BIGINT NOT NULL,
                    unique_record_hashes BIGINT NOT NULL,
                    quarantined_rows BIGINT NOT NULL,
                    api_limit_hit BOOLEAN NOT NULL,
                    status VARCHAR NOT NULL,
                    batch_id VARCHAR,
                    file_path VARCHAR,
                    file_checksum VARCHAR,
                    source_field_count INTEGER,
                    error_message VARCHAR,
                    updated_at_utc VARCHAR NOT NULL,
                    PRIMARY KEY (source_name, partition_key)
                )
                """
            )
            # Schema migration: add domain column if upgrading from an older DB
            cols = {c[0] for c in con.execute("DESCRIBE coverage_partitions").fetchall()}
            if "domain" not in cols:
                con.execute("ALTER TABLE coverage_partitions ADD COLUMN domain VARCHAR")

    def migrate_legacy_statuses(self) -> int:
        """Migrate legacy lowercase statuses to the 6-state taxonomy and populate domain."""
        with self._connect() as con:
            rows = con.execute(
                "SELECT source_name, partition_key, aggr_level, status, domain FROM coverage_partitions"
            ).fetchall()
            updated = 0
            for source_name, pkey, aggr_level, status, domain in rows:
                new_domain = domain or infer_domain(source_name, aggr_level)
                new_status = status
                if status in LEGACY_STATUS_MAP:
                    if source_name == "comtrade" and status == "complete":
                        # Comtrade partitions must be verified via DA + partner-sum before VERIFIED
                        new_status = "EXTRACTED_UNVERIFIED"
                    else:
                        new_status = LEGACY_STATUS_MAP[status]
                if new_status != status or new_domain != domain:
                    con.execute(
                        """
                        UPDATE coverage_partitions
                        SET status = ?, domain = ?
                        WHERE source_name = ? AND partition_key = ?
                        """,
                        [new_status, new_domain, source_name, pkey],
                    )
                    updated += 1
        return updated

    def is_partition_complete(self, source_name: str, partition_key: str) -> bool:
        """Return True ONLY for VERIFIED partitions; NOT_PUBLISHED must be re-polled."""
        with self._connect() as con:
            row = con.execute(
                """
                SELECT status, api_limit_hit
                FROM coverage_partitions
                WHERE source_name = ? AND partition_key = ?
                """,
                [source_name, partition_key],
            ).fetchone()
        if not row:
            return False
        status, api_limit_hit = row
        return status == "VERIFIED" and not api_limit_hit

    def record_partition(self, entry: PartitionCoverage) -> None:
        domain = entry.domain or infer_domain(entry.source_name, entry.aggr_level)
        with self._connect() as con:
            con.execute(
                """
                INSERT OR REPLACE INTO coverage_partitions (
                    source_name, partition_key, domain, reporter_code, period, flow_code,
                    aggr_level, cmd_scope, upstream_expected_rows, extracted_rows,
                    unique_record_hashes, quarantined_rows, api_limit_hit, status,
                    batch_id, file_path, file_checksum, source_field_count,
                    error_message, updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    entry.source_name,
                    entry.partition_key,
                    domain,
                    entry.reporter_code,
                    entry.period,
                    entry.flow_code,
                    entry.aggr_level,
                    entry.cmd_scope,
                    entry.upstream_expected_rows,
                    entry.extracted_rows,
                    entry.unique_record_hashes,
                    entry.quarantined_rows,
                    entry.api_limit_hit,
                    entry.status,
                    entry.batch_id,
                    entry.file_path,
                    entry.file_checksum,
                    entry.source_field_count,
                    entry.error_message,
                    entry.updated_at_utc,
                ],
            )

    def record_failure(self, entry: PartitionCoverage) -> None:
        """Record a failed fetch without discarding data that was already verified.

        A failed first load is FAILED and blocks the gate. A failed refresh of a VERIFIED partition
        keeps it VERIFIED (its Bronze data is intact, only older) and notes the error.
        """
        if not self.is_partition_complete(entry.source_name, entry.partition_key):
            self.record_partition(entry)
            return
        with self._connect() as con:
            con.execute(
                "UPDATE coverage_partitions SET error_message = ? WHERE source_name = ? AND partition_key = ?",
                [f"{REFRESH_FAILED_PREFIX}{entry.error_message}", entry.source_name, entry.partition_key],
            )

    def failed_refreshes(self) -> list[str]:
        """Partitions still served from older verified data because their latest refresh failed."""
        return [
            f"{p['source_name']}|{p['partition_key']}: {p['error_message']}"
            for p in self.list_partitions()
            if str(p["error_message"] or "").startswith(REFRESH_FAILED_PREFIX)
        ]

    def delete_partition(self, source_name: str, partition_key: str) -> None:
        """Drop a registry entry superseded by finer-grained partitions (after auto-subdivision)."""
        with self._connect() as con:
            con.execute(
                "DELETE FROM coverage_partitions WHERE source_name = ? AND partition_key = ?",
                [source_name, partition_key],
            )

    def update_status_where(
        self,
        *,
        source_name: str,
        period: str,
        flow_code: str,
        aggr_level: int,
        new_status: PartitionStatus,
        upstream_expected_rows: int | None = None,
        error_message: str | None = None,
        domain: str | None = None,
        skip_pending: bool = False,
    ) -> int:
        """Update verification status for matching partitions (optionally within one domain)."""
        now_iso = datetime.now(UTC).isoformat()
        with self._connect() as con:
            if upstream_expected_rows is not None:
                res = con.execute(
                    """
                    UPDATE coverage_partitions
                    SET status = ?, upstream_expected_rows = ?, error_message = ?, updated_at_utc = ?
                    WHERE source_name = ? AND period = ? AND flow_code = ? AND aggr_level = ?
                      AND (CAST(? AS VARCHAR) IS NULL OR domain = ?)
                      AND NOT (? AND status = 'PENDING')
                    """,
                    [
                        new_status,
                        upstream_expected_rows,
                        error_message,
                        now_iso,
                        source_name,
                        period,
                        flow_code,
                        aggr_level,
                        domain,
                        domain,
                        skip_pending,
                    ],
                )
            else:
                res = con.execute(
                    """
                    UPDATE coverage_partitions
                    SET status = ?, error_message = ?, updated_at_utc = ?
                    WHERE source_name = ? AND period = ? AND flow_code = ? AND aggr_level = ?
                      AND (CAST(? AS VARCHAR) IS NULL OR domain = ?)
                      AND NOT (? AND status = 'PENDING')
                    """,
                    [
                        new_status,
                        error_message,
                        now_iso,
                        source_name,
                        period,
                        flow_code,
                        aggr_level,
                        domain,
                        domain,
                        skip_pending,
                    ],
                )
            return res.rowcount

    def list_partitions(self, source_name: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as con:
            if source_name:
                df = con.execute(
                    "SELECT * FROM coverage_partitions WHERE source_name = ? ORDER BY partition_key",
                    [source_name],
                ).fetchdf()
            else:
                df = con.execute(
                    "SELECT * FROM coverage_partitions ORDER BY source_name, partition_key"
                ).fetchdf()
        return df.to_dict(orient="records")

    def summary_by_source(self) -> list[dict[str, Any]]:
        with self._connect() as con:
            df = con.execute(
                """
                SELECT
                    source_name,
                    COUNT(*) AS total_partitions,
                    CAST(SUM(CASE WHEN status = 'VERIFIED' THEN 1 ELSE 0 END) AS BIGINT) AS verified,
                    CAST(SUM(CASE WHEN status = 'EXTRACTED_UNVERIFIED' THEN 1 ELSE 0 END) AS BIGINT) AS extracted_unverified,
                    CAST(SUM(CASE WHEN status = 'NOT_PUBLISHED' THEN 1 ELSE 0 END) AS BIGINT) AS not_published,
                    CAST(SUM(CASE WHEN status = 'TRUNCATED' THEN 1 ELSE 0 END) AS BIGINT) AS truncated,
                    CAST(SUM(CASE WHEN status = 'FAILED' THEN 1 ELSE 0 END) AS BIGINT) AS failed,
                    CAST(SUM(CASE WHEN status = 'PENDING' THEN 1 ELSE 0 END) AS BIGINT) AS pending,
                    SUM(upstream_expected_rows) AS sum_upstream_expected_rows,
                    CAST(SUM(extracted_rows) AS BIGINT) AS sum_extracted_rows,
                    CAST(SUM(unique_record_hashes) AS BIGINT) AS sum_unique_hashes,
                    CAST(SUM(quarantined_rows) AS BIGINT) AS sum_quarantined_rows,
                    MAX(source_field_count) AS max_source_fields
                FROM coverage_partitions
                GROUP BY source_name
                ORDER BY source_name
                """
            ).fetchdf()
        return df.to_dict(orient="records")

    def evaluate_domain_gates(self) -> dict[str, dict[str, Any]]:
        """Evaluate Gold gate independently per domain. NOT_PUBLISHED never blocks."""
        target_domains = [
            "maritime",
            "commodity",
            "trade_hs2",
            "trade_hs4_energy",
            "trade_hs4",
            "trade_hs6",
            "trade_annual",
        ]
        with self._connect() as con:
            rows = con.execute(
                """
                SELECT
                    domain,
                    COUNT(*) AS total,
                    CAST(SUM(CASE WHEN status = 'VERIFIED' THEN 1 ELSE 0 END) AS BIGINT) AS verified,
                    CAST(SUM(CASE WHEN status = 'EXTRACTED_UNVERIFIED' THEN 1 ELSE 0 END) AS BIGINT) AS extracted_unverified,
                    CAST(SUM(CASE WHEN status = 'NOT_PUBLISHED' THEN 1 ELSE 0 END) AS BIGINT) AS not_published,
                    CAST(SUM(CASE WHEN status = 'TRUNCATED' THEN 1 ELSE 0 END) AS BIGINT) AS truncated,
                    CAST(SUM(CASE WHEN status = 'FAILED' THEN 1 ELSE 0 END) AS BIGINT) AS failed,
                    CAST(SUM(CASE WHEN status = 'PENDING' THEN 1 ELSE 0 END) AS BIGINT) AS pending
                FROM coverage_partitions
                GROUP BY domain
                """
            ).fetchall()

        stats_by_domain = {r[0]: r for r in rows}
        gates: dict[str, dict[str, Any]] = {}
        for dom in target_domains:
            if dom not in stats_by_domain:
                gates[dom] = {
                    "gate": "BLOCKED",
                    "total_partitions": 0,
                    "verified": 0,
                    "extracted_unverified": 0,
                    "not_published": 0,
                    "truncated": 0,
                    "failed": 0,
                    "pending": 0,
                    "blockers": ["No partitions registered for this domain."],
                }
                continue
            _, total, verified, unverified, not_pub, truncated, failed, pending = stats_by_domain[dom]
            blockers: list[str] = []
            if failed > 0:
                blockers.append(f"{failed} FAILED partition(s)")
            if truncated > 0:
                blockers.append(f"{truncated} TRUNCATED partition(s) hit API limits")
            if unverified > 0:
                blockers.append(f"{unverified} EXTRACTED_UNVERIFIED partition(s)")
            if pending > 0:
                blockers.append(f"{pending} PENDING partition(s)")
            if verified == 0:
                blockers.append("0 VERIFIED partitions")

            gates[dom] = {
                "gate": "APPROVED" if not blockers else "BLOCKED",
                "total_partitions": int(total),
                "verified": int(verified),
                "extracted_unverified": int(unverified),
                "not_published": int(not_pub),
                "truncated": int(truncated),
                "failed": int(failed),
                "pending": int(pending),
                "blockers": blockers,
            }
        return gates
