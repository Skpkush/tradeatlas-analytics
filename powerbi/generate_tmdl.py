"""Generate TMDL table files for Power BI PBIP from exported Gold Parquet schemas.

Existing files are kept: Power BI Desktop adds lineage tags, formats and date hierarchies that a
regeneration would destroy. Use ``find_schema_drift`` to see where data and model differ.
"""

from __future__ import annotations

import re
from pathlib import Path

import duckdb

DATA_DIR = Path("powerbi/data")
TABLES_DIR = Path("powerbi/TradeAtlas.SemanticModel/definition/tables")

MODEL_TABLES: list[str] = [
    "dim_date",
    "dim_country",
    "dim_industry",
    "dim_trade_flow",
    "dim_hs_classification",
    "dim_chokepoint",
    "dim_price_benchmark",
    "fct_bilateral_trade",
    "fct_energy_hs4_imports",
    "fct_commodity_price",
    "fct_chokepoint_activity",
    "mart_sourcing_risk",
    "mart_hormuz_energy_impact",
    "mart_maritime_structural_events",
    "mart_data_reliability",
    "ops_status",
    "mart_alternative_suppliers",
]


def _duckdb_to_tmdl_type(dtype: str) -> str:
    d = dtype.upper()
    if "INT" in d:
        return "int64"
    if any(k in d for k in ("DOUBLE", "FLOAT", "DECIMAL", "NUMERIC")):
        return "double"
    if "BOOL" in d:
        return "boolean"
    if "DATE" in d or "TIMESTAMP" in d:
        return "dateTime"
    return "string"


def find_schema_drift(data_dir: Path = DATA_DIR, tables_dir: Path = TABLES_DIR) -> list[str]:
    """List column differences between exported Parquet files and the TMDL model."""
    messages: list[str] = []
    con = duckdb.connect()
    for tbl in MODEL_TABLES:
        pq, tmdl = data_dir / f"{tbl}.parquet", tables_dir / f"{tbl}.tmdl"
        if not pq.exists():
            continue
        if not tmdl.exists():
            messages.append(f"{tbl}: no TMDL file")
            continue
        exported = {r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{pq.as_posix()}')").fetchall()}
        modelled = set(re.findall(r"^\s+sourceColumn: (\S+)", tmdl.read_text(encoding="utf-8"), re.MULTILINE))
        if exported != modelled:
            messages.append(
                f"{tbl}: only in data {sorted(exported - modelled)}, only in model {sorted(modelled - exported)}"
            )
    con.close()
    return messages


def generate_tmdl_tables(
    data_dir: Path = DATA_DIR,
    tables_dir: Path = TABLES_DIR,
    *,
    overwrite: bool = False,
) -> None:
    tables_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()

    for tbl in MODEL_TABLES:
        out_file = tables_dir / f"{tbl}.tmdl"
        if out_file.exists() and not overwrite:
            print(f"Kept existing {out_file}")
            continue
        pq = data_dir / f"{tbl}.parquet"
        cols = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{pq.as_posix()}')").fetchall()
        lines = [f"table {tbl}", ""]
        for col_name, col_type, *_ in cols:
            tmdl_type = _duckdb_to_tmdl_type(col_type)
            lines.extend(
                [
                    f"\tcolumn {col_name}",
                    f"\t\tdataType: {tmdl_type}",
                    f"\t\tsourceColumn: {col_name}",
                    "",
                ]
            )
        lines.extend(
            [
                f"\tpartition {tbl} = m",
                "\t\tmode: import",
                "\t\tsource =",
                "\t\t\tlet",
                f'\t\t\t\tSource = Parquet.Document(File.Contents(DataFolder & "\\{tbl}.parquet"))',
                "\t\t\tin",
                "\t\t\t\tSource",
                "",
            ]
        )
        out_file.write_text("\n".join(lines), encoding="utf-8")
        print(f"Generated {out_file} ({len(cols)} columns)")
    con.close()


if __name__ == "__main__":
    generate_tmdl_tables()
