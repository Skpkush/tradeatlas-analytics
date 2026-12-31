-- Gold Dimension: dim_date (portable ANSI SQL across DuckDB and Databricks)
-- Conformed calendar dimension covering all dates across trade, commodity prices, and maritime facts.

with all_dates as (
    select distinct reporting_month as date_day from {{ ref('trade_monthly') }}
    union
    select distinct price_month as date_day from {{ ref('commodity_prices') }}
    union
    select distinct activity_date as date_day from {{ ref('port_activity') }}
    union
    select distinct activity_date as date_day from {{ ref('chokepoint_activity') }}
)

select
    cast(
        extract(year from date_day) * 10000
        + extract(month from date_day) * 100
        + extract(day from date_day)
        as integer
    ) as date_key,
    date_day,
    cast(extract(year from date_day) as integer) as calendar_year,
    cast(extract(month from date_day) as integer) as calendar_month,
    cast(extract(day from date_day) as integer) as calendar_day,
    cast(extract(quarter from date_day) as integer) as calendar_quarter,
    cast(
        extract(year from date_day) * 100 + extract(month from date_day)
        as string
    ) as year_month_code,
    (extract(day from date_day) = 1) as is_month_start,
    cast(date_trunc('month', date_day) as date) as month_start
from all_dates
where date_day is not null
