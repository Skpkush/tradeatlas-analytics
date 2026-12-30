-- Gold Mart: do India's fuel import costs follow world prices, and after how many months?
-- Correlates monthly % changes (not levels, which trend together) at lags of 0 to 6 months.
-- Correlation is association only.

with benchmark_map as (
    select '2701' as hs_code, 'Coal, Australian' as price_benchmark_key
    union all select '2709', 'Crude oil, average'
    union all select '2710', 'Crude oil, average'
    union all select '2711', 'Liquefied natural gas, Japan'
),

lags as (
    select 0 as lag_months
    union all select 1
    union all select 2
    union all select 3
    union all select 4
    union all select 5
    union all select 6
),

unit_values as (
    select
        hs_code,
        fuel_name,
        reporting_month,
        sum(case when net_weight_tons > 0 then trade_value_usd end) / sum(net_weight_tons) as unit_value_usd_per_ton
    from {{ ref('fct_energy_hs4_imports') }}
    group by 1, 2, 3
),

import_changes as (
    select
        *,
        unit_value_usd_per_ton
            / lag(unit_value_usd_per_ton) over (partition by hs_code order by reporting_month) - 1 as import_change
    from unit_values
),

price_changes as (
    select
        price_benchmark_key,
        price_month,
        price_analytical
            / nullif(lag(price_analytical) over (partition by price_benchmark_key order by price_month), 0)
            - 1 as price_change
    from {{ ref('fct_commodity_price') }}
),

correlations as (
    select
        i.hs_code,
        i.fuel_name,
        b.price_benchmark_key,
        l.lag_months,
        corr(i.import_change, p.price_change) as correlation,
        count(*) as months_compared
    from import_changes i
    join benchmark_map b on i.hs_code = b.hs_code
    cross join lags l
    join price_changes p
        on p.price_benchmark_key = b.price_benchmark_key
       and i.reporting_month = cast({{ dbt.dateadd('month', 'l.lag_months', 'p.price_month') }} as date)
    where i.import_change is not null and p.price_change is not null
    group by 1, 2, 3, 4
)

select
    concat_ws('|', hs_code, cast(lag_months as string)) as price_link_key,
    hs_code as hs4_code,
    fuel_name,
    price_benchmark_key,
    lag_months,
    correlation,
    months_compared,
    -- Rough 95% band for "no relationship"
    2.0 / sqrt(months_compared) as noise_band,
    (abs(correlation) > 2.0 / sqrt(months_compared)) as is_above_noise,
    (row_number() over (partition by hs_code order by correlation desc) = 1) as is_strongest_lag
from correlations
