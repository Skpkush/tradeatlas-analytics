-- Test: Crude oil, average 1960-01-01 (1.63 -> 1.60) MUST be classified as PRECISION_ROUNDING.

select
    commodity_price_key,
    prior_price_usd,
    benchmark_price_usd,
    inferred_decimals,
    revision_type
from {{ ref('commodity_prices_version_history') }}
where price_month = cast('1960-01-01' as date)
  and commodity_name = 'Crude oil, average'
  and is_current = true
  and revision_type != 'PRECISION_ROUNDING'
