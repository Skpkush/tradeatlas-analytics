"""Generate schema-exact TMDL table files for Power BI PBIP from exported Gold Parquet schemas."""

from __future__ import annotations

from pathlib import Path

import duckdb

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


def generate_tmdl_tables(
    data_dir: Path = Path("powerbi/data"),
    tables_dir: Path = Path("powerbi/TradeAtlas.SemanticModel/definition/tables"),
) -> None:
    tables_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()

    for tbl in MODEL_TABLES:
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
        out_file = tables_dir / f"{tbl}.tmdl"
        out_file.write_text("\n".join(lines), encoding="utf-8")
        print(f"Generated {out_file} ({len(cols)} columns)")
    con.close()


if __name__ == "__main__":
    generate_tmdl_tables()
