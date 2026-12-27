-- Gold Dimension: dim_price_benchmark (71 World Bank Pink Sheet commodity benchmarks)

select
    commodity_name as price_benchmark_key,
    commodity_name,
    max(price_unit) as price_unit,
    min(price_month) as first_available_month,
    max(price_month) as latest_available_month,
    count(*) as total_months_tracked,
    count(benchmark_price_usd) as non_null_months
from {{ ref('commodity_prices') }}
group by 1, 2
