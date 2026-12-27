-- Gold Fact: fct_commodity_price (approved domain: commodity)
-- Declared grain: 1 row per commodity_price_key (price_month x commodity_name).
-- Preserves official benchmark_price_usd alongside price_analytical and price_source_batch_id.

select
    c.commodity_price_key,
    d.date_key,
    c.price_month,
    c.commodity_name as price_benchmark_key,
    c.price_unit,
    c.benchmark_price_usd,
    c.price_analytical,
    c.price_source_batch_id,
    c.is_precision_restored,
    c.latest_revision_type,
    c.batch_id,
    c.record_hash
from {{ ref('commodity_prices') }} c
join {{ ref('dim_date') }} d
    on c.price_month = d.date_day
