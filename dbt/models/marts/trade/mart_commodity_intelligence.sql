-- Gold Mart: mart_commodity_intelligence (approved domain: commodity)
-- Uses price_analytical (precision-restored where source rounded) for returns and rolling volatility,
-- while preserving the official latest benchmark_price_usd and price_source_batch_id.

with with_lags as (
    select
        commodity_price_key,
        date_key,
        price_month,
        price_benchmark_key,
        price_unit,
        benchmark_price_usd,
        price_analytical,
        price_source_batch_id,
        is_precision_restored,
        lag(price_analytical, 1) over (
            partition by price_benchmark_key
            order by price_month
        ) as prev_month_price_analytical,
        lag(price_analytical, 12) over (
            partition by price_benchmark_key
            order by price_month
        ) as prev_year_price_analytical
    from {{ ref('fct_commodity_price') }}
),

with_returns as (
    select
        *,
        case
            when price_analytical is not null
             and prev_month_price_analytical is not null
             and prev_month_price_analytical != 0
                then ((price_analytical - prev_month_price_analytical) / abs(prev_month_price_analytical)) * 100.0
            else null
        end as mom_return_pct,
        case
            when price_analytical is not null
             and prev_year_price_analytical is not null
             and prev_year_price_analytical != 0
                then ((price_analytical - prev_year_price_analytical) / abs(prev_year_price_analytical)) * 100.0
            else null
        end as yoy_change_pct
    from with_lags
)

select
    commodity_price_key,
    date_key,
    price_month,
    price_benchmark_key,
    price_unit,
    benchmark_price_usd,
    price_analytical,
    price_source_batch_id,
    is_precision_restored,
    mom_return_pct,
    yoy_change_pct,
    avg(price_analytical) over (
        partition by price_benchmark_key
        order by price_month
        rows between 11 preceding and current row
    ) as rolling_12m_avg_price,
    stddev_samp(mom_return_pct) over (
        partition by price_benchmark_key
        order by price_month
        rows between 11 preceding and current row
    ) as rolling_12m_return_volatility_pct,
    min(price_analytical) over (
        partition by price_benchmark_key
        order by price_month
        rows between 11 preceding and current row
    ) as rolling_12m_min_price,
    max(price_analytical) over (
        partition by price_benchmark_key
        order by price_month
        rows between 11 preceding and current row
    ) as rolling_12m_max_price
from with_returns
