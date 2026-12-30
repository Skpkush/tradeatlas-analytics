"""Pure analytical helpers & data loaders for the TradeAtlas Streamlit app."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent / "data"


@dataclass(frozen=True)
class ShockSimulationResult:
    annual_import_usd_m: float
    partner_share_pct: float
    supply_reduction_pct: float
    exposed_trade_usd_m: float
    exposed_share_of_total_pct: float
    caveat: str


def simulate_sourcing_shock(
    annual_import_usd_m: float,
    partner_share_pct: float,
    supply_reduction_pct: float,
) -> ShockSimulationResult:
    """Estimate gross exposed trade value under a hypothetical partner supply reduction.

    Assumes constant prices and no inventory, replacement sourcing, or other mitigation.
    """
    if annual_import_usd_m < 0:
        raise ValueError("annual_import_usd_m must be non-negative")
    if not (0.0 <= partner_share_pct <= 100.0):
        raise ValueError("partner_share_pct must be between 0 and 100")
    if not (0.0 <= supply_reduction_pct <= 100.0):
        raise ValueError("supply_reduction_pct must be between 0 and 100")

    exposed_share = (partner_share_pct / 100.0) * (supply_reduction_pct / 100.0) * 100.0
    exposed_usd_m = annual_import_usd_m * (exposed_share / 100.0)
    return ShockSimulationResult(
        annual_import_usd_m=annual_import_usd_m,
        partner_share_pct=partner_share_pct,
        supply_reduction_pct=supply_reduction_pct,
        exposed_trade_usd_m=round(exposed_usd_m, 2),
        exposed_share_of_total_pct=round(exposed_share, 2),
        caveat=(
            "Illustrative gross exposure only: assumes constant prices and no inventory, "
            "replacement sourcing, or other mitigation. Not a predicted financial loss."
        ),
    )


def rank_products_by_replacement_difficulty(risk: pd.DataFrame, alternatives: pd.DataFrame) -> pd.DataFrame:
    """Compare each product's largest supplier with what direct alternative exporters sell to other countries.

    `share_needed_pct` is the part of those exports India would need if the largest supplier stopped completely.
    Re-export hubs and suppliers linked to the largest one are left out, because they often resell its goods.
    """
    direct = alternatives[~alternatives["is_reexport_hub"] & ~alternatives["linked_to_top_supplier"]]
    others = direct.groupby("hs4_code", as_index=False).agg(other_exports_usd=("spare_exports_usd", "sum"))
    latest = risk[risk["ref_year"] == risk["ref_year"].max()].merge(others, on="hs4_code", how="left")
    # Zero or missing alternatives give no ratio instead of an infinite one
    available = latest["other_exports_usd"].where(latest["other_exports_usd"] > 0)
    latest["share_needed_pct"] = 100 * latest["top_supplier_imports_usd"] / available
    return latest.sort_values("share_needed_pct", ascending=False, na_position="first").reset_index(drop=True)


def load_gold_table(name: str, data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Load a curated Gold Parquet snapshot exported by app.export_gold_snapshots."""
    path = data_dir / f"{name}.parquet"
    if not path.exists():
        raise FileNotFoundError(
            f"Missing curated Gold export {path}. Run: python -m app.export_gold_snapshots"
        )
    return pd.read_parquet(path)
