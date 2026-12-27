-- Test: Silver-to-Gold value reconciliation & zero join fan-out across all 4 Gold facts and trade marts.

with checks as (
    select
        'fct_bilateral_trade_rows' as check_name,
        (select count(*) from {{ ref('trade_monthly') }}) as silver_val,
        (select count(*) from {{ ref('fct_bilateral_trade') }}) as gold_val

    union all

    select
        'fct_bilateral_trade_usd' as check_name,
        (select sum(trade_value_usd) from {{ ref('trade_monthly') }}) as silver_val,
        (select sum(trade_value_usd) from {{ ref('fct_bilateral_trade') }}) as gold_val

    union all

    select
        'mart_india_trade_usd' as check_name,
        (select sum(trade_value_usd) from {{ ref('trade_monthly') }} where reporter_code = 699) as silver_val,
        (select sum(bilateral_trade_value_usd) from {{ ref('mart_india_trade') }}) as gold_val

    union all

    select
        'mart_sourcing_risk_usd' as check_name,
        (select sum(trade_value_usd) from {{ ref('trade_monthly') }}) as silver_val,
        (select sum(total_bilateral_usd) from {{ ref('mart_sourcing_risk') }}) as gold_val

    union all

    select
        'fct_commodity_price_rows' as check_name,
        (select count(*) from {{ ref('commodity_prices') }}) as silver_val,
        (select count(*) from {{ ref('fct_commodity_price') }}) as gold_val

    union all

    select
        'fct_port_activity_rows' as check_name,
        (select count(*) from {{ ref('port_activity') }}) as silver_val,
        (select count(*) from {{ ref('fct_port_activity') }}) as gold_val

    union all

    select
        'fct_chokepoint_activity_rows' as check_name,
        (select count(*) from {{ ref('chokepoint_activity') }}) as silver_val,
        (select count(*) from {{ ref('fct_chokepoint_activity') }}) as gold_val
)

select *
from checks
where abs(silver_val - gold_val) > 1.0
