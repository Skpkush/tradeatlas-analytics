-- Gold Mart: mart_india_trade (approved domain: trade_hs2)
-- Monthly India trade by HS2 chapter and flow (M = CIF, X = FOB — never summed across valuation bases).
-- Flags classification_break (crossing 2022-04 in Ch.30/85), partner_basis_break (crossing 2023-01), and is_partial_year.

with year_completeness as (
    select
        ref_year,
        (count(distinct ref_month) < 12) as is_partial_year
    from {{ ref('fct_bilateral_trade') }}
    where reporter_country_key = 699
    group by 1
),

monthly as (
    select
        t.reporter_country_key,
        t.reporting_period,
        t.reporting_month,
        t.ref_year,
        t.ref_month,
        y.is_partial_year,
        t.trade_flow_key,
        t.flow_name,
        t.valuation_basis,
        t.hs2_code,
        t.industry_key,
        max(t.hs_classification_key) as classification_code,
        'CHAPTER_LEVEL_HS2' as aggregation_label,
        sum(t.trade_value_usd) as bilateral_trade_value_usd,
        sum(case when t.partner_type in ('COUNTRY', 'TAIWAN_PROXY') then t.trade_value_usd else 0 end) as ranked_partner_trade_usd,
        sum(case when t.partner_type = 'SPECIAL_OR_NES' then t.trade_value_usd else 0 end) as special_or_nes_trade_usd,
        sum(case when t.partner_type = 'SELF' then t.trade_value_usd else 0 end) as self_trade_usd,
        count(distinct case when t.partner_type in ('COUNTRY', 'TAIWAN_PROXY') and t.trade_value_usd > 0 then t.partner_country_key end) as active_ranked_partners
    from {{ ref('fct_bilateral_trade') }} t
    join year_completeness y on t.ref_year = y.ref_year
    where t.reporter_country_key = 699
    group by 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11
),

with_lags as (
    select
        *,
        lag(bilateral_trade_value_usd, 1) over (
            partition by reporter_country_key, trade_flow_key, hs2_code
            order by reporting_month
        ) as prev_month_trade_usd,
        lag(bilateral_trade_value_usd, 12) over (
            partition by reporter_country_key, trade_flow_key, hs2_code
            order by reporting_month
        ) as prev_year_trade_usd,
        lag(reporting_month, 12) over (
            partition by reporter_country_key, trade_flow_key, hs2_code
            order by reporting_month
        ) as prev_year_month
    from monthly
)

select
    concat_ws('|', cast(reporter_country_key as varchar), reporting_period, trade_flow_key, hs2_code) as india_trade_key,
    reporter_country_key,
    reporting_period,
    reporting_month,
    ref_year,
    ref_month,
    is_partial_year,
    trade_flow_key,
    flow_name,
    valuation_basis,
    hs2_code,
    industry_key,
    aggregation_label,
    classification_code,
    case
        when classification_code = 'H5' then 'HS2017'
        when classification_code = 'H6' then 'HS2022'
        else 'MIXED'
    end as hs_regime,
    case
        when ref_year < 2023 then 'PRE_2023'
        else 'POST_2023'
    end as partner_basis_regime,
    bilateral_trade_value_usd,
    ranked_partner_trade_usd,
    special_or_nes_trade_usd,
    self_trade_usd,
    active_ranked_partners,
    case
        when prev_month_trade_usd is not null and prev_month_trade_usd > 0
            then ((bilateral_trade_value_usd - prev_month_trade_usd) / prev_month_trade_usd) * 100.0
        else null
    end as mom_growth_pct,
    case
        when prev_year_trade_usd is not null and prev_year_trade_usd > 0
            then ((bilateral_trade_value_usd - prev_year_trade_usd) / prev_year_trade_usd) * 100.0
        else null
    end as yoy_growth_pct,
    case
        when hs2_code in ('30', '85')
         and prev_year_month is not null
         and reporting_month >= cast('2022-04-01' as date)
         and prev_year_month < cast('2022-04-01' as date)
            then true
        else false
    end as classification_break,
    case
        when prev_year_month is not null
         and reporting_month >= cast('2023-01-01' as date)
         and prev_year_month < cast('2023-01-01' as date)
            then true
        else false
    end as partner_basis_break
from with_lags
