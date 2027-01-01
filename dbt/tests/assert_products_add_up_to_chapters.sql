-- Products must add up to the chapter they belong to, and partners must add up to the world total.

with products as (
    select reporting_month, flow_code, left(hs4_code, 2) as hs2_code, sum(trade_value_usd) as products_usd
    from {{ ref('mart_product_trade_monthly') }}
    group by 1, 2, 3
),

chapters as (
    select reporting_month, flow_code, hs2_code, sum(trade_value_usd) as chapter_usd
    from {{ ref('trade_monthly') }}
    where reporter_code = 699
    group by 1, 2, 3
),

partners as (
    select
        reporting_month, flow_code, hs4_code,
        sum(case when is_world_total then trade_value_usd else 0 end) as world_usd,
        sum(case when is_world_total then 0 else trade_value_usd end) as partners_usd
    from {{ ref('trade_products_hs4') }}
    group by 1, 2, 3
)

select 'chapter' as check_name, p.reporting_month, p.flow_code, p.hs2_code as code, p.products_usd as actual, c.chapter_usd as expected
from products p
join chapters c on p.reporting_month = c.reporting_month and p.flow_code = c.flow_code and p.hs2_code = c.hs2_code
where abs(p.products_usd - c.chapter_usd) > 0.005 * c.chapter_usd

union all

select 'world', reporting_month, flow_code, hs4_code, partners_usd, world_usd
from partners
where abs(partners_usd - world_usd) > greatest(1.0, 0.0001 * world_usd)
