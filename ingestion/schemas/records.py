"""Pydantic record schemas for Bronze ingestion validation."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ComtradeTradeRecord(BaseModel):
    model_config = ConfigDict(extra="allow")

    period: str | int
    reporterCode: int
    partnerCode: int
    partner2Code: int = 0
    flowCode: str
    cmdCode: str
    classificationCode: str | None = None
    customsCode: str | None = None
    motCode: int | None = None
    primaryValue: float | None = None
    netWgt: float | None = None
    qty: float | None = None
    qtyUnitCode: int | None = None


class WorldBankPriceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price_month: str = Field(..., pattern=r"^\d{4}-\d{2}-01$")
    raw_period: str
    commodity_name: str = Field(..., min_length=1)
    price_unit: str | None = None
    benchmark_price_usd: float | None = None


class PortWatchPortActivityRecord(BaseModel):
    model_config = ConfigDict(extra="allow")

    portid: str
    portname: str | None = None
    country: str | None = None
    ISO3: str | None = None
    year: int
    month: int
    day: int
    portcalls: int | float | None = None


class PortWatchChokepointActivityRecord(BaseModel):
    model_config = ConfigDict(extra="allow")

    portid: str
    portname: str | None = None
    year: int
    month: int
    day: int
    n_total: int | float | None = None
