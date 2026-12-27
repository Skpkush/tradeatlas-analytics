-- Gold Mart: mart_sourcing_risk (approved domain: trade_hs2 — CHAPTER-LEVEL HS2 concentration, not product-level)
-- Ranks COUNTRY and TAIWAN_PROXY (490) partners (denominator = COUNTRY_AND_TAIWAN_PROXY_USD).
-- Excludes SPECIAL_OR_NES (e.g. 899) and SELF (699) from rankings and reports their shares separately (denominator = TOTAL_BILATERAL_USD).
-- Publishes BOTH hhi_as_reported AND hhi_china_hk_combined (156 + 344 combined).
-- Includes is_partial_year, classification_break (crossing 2022-04 on Ch.30/85), and partner_basis_break (crossing 2023-01).
-- Never compares partial years with full years in YoY deltas.

with annual_totals as (
    select
        reporter_country_key,
        ref_year,
        trade_flow_key,
        flow_name,
        valuation_basis,
        hs2_code,
        industry_key,
        count(distinct ref_month) as months_reported,
        (count(distinct ref_month) < 12) as is_partial_year,
        min(hs_classification_key) as min_classification_code,
        max(hs_classification_key) as max_classification_code,
        sum(trade_value_usd) as total_bilateral_usd,
        sum(case when partner_type in ('COUNTRY', 'TAIWAN_PROXY') then trade_value_usd else 0 end) as ranked_partners_bilateral_usd,
        sum(case when partner_type = 'TAIWAN_PROXY' then trade_value_usd else 0 end) as taiwan_proxy_usd,
        sum(case when partner_type = 'SPECIAL_OR_NES' then trade_value_usd else 0 end) as special_or_nes_usd,
        sum(case when partner_type = 'SELF' then trade_value_usd else 0 end) as self_usd
    from {{ ref('fct_bilateral_trade') }}
    group by 1, 2, 3, 4, 5, 6, 7
),

-- 1. As-reported ranked partners (COUNTRY + TAIWAN_PROXY)
ranked_partner_annual as (
    select
        reporter_country_key,
        ref_year,
        trade_flow_key,
        hs2_code,
        partner_country_key,
        partner_country_name,
        partner_type,
        sum(trade_value_usd) as partner_trade_usd
    from {{ ref('fct_bilateral_trade') }}
    where partner_type in ('COUNTRY', 'TAIWAN_PROXY')
      and trade_value_usd > 0
    group by 1, 2, 3, 4, 5, 6, 7
),

ranked_shares as (
    select
        c.reporter_country_key,
        c.ref_year,
        c.trade_flow_key,
        c.hs2_code,
        c.partner_country_key,
        c.partner_country_name,
        c.partner_type,
        c.partner_trade_usd,
        (c.partner_trade_usd / nullif(t.ranked_partners_bilateral_usd, 0)) * 100.0 as partner_share_pct,
        row_number() over (
            partition by c.reporter_country_key, c.ref_year, c.trade_flow_key, c.hs2_code
            order by c.partner_trade_usd desc, c.partner_country_key asc
        ) as partner_rank
    from ranked_partner_annual c
    join annual_totals t
        on c.reporter_country_key = t.reporter_country_key
       and c.ref_year = t.ref_year
       and c.trade_flow_key = t.trade_flow_key
       and c.hs2_code = t.hs2_code
),

agg_as_reported as (
    select
        reporter_country_key,
        ref_year,
        trade_flow_key,
        hs2_code,
        count(*) as active_ranked_partners,
        sum(case when partner_country_key = 490 then 1 else 0 end) as taiwan_490_included_count,
        sum(partner_share_pct) as ranked_shares_sum_pct,
        sum(power(partner_share_pct, 2)) as hhi_as_reported,
        max(case when partner_rank = 1 then partner_country_name end) as top_1_partner_name,
        max(case when partner_rank = 1 then partner_share_pct end) as top_1_partner_share_pct,
        sum(case when partner_rank <= 3 then partner_share_pct else 0 end) as top_3_partner_share_pct
    from ranked_shares
    group by 1, 2, 3, 4
),

-- 2. Sensitivity: China (156) + Hong Kong (344) combined into one entity
combined_partner_annual as (
    select
        reporter_country_key,
        ref_year,
        trade_flow_key,
        hs2_code,
        case when partner_country_key in (156, 344) then 156344 else partner_country_key end as entity_key,
        case when partner_country_key in (156, 344) then 'China + Hong Kong SAR (Combined)' else partner_country_name end as entity_name,
        sum(trade_value_usd) as entity_trade_usd
    from {{ ref('fct_bilateral_trade') }}
    where partner_type in ('COUNTRY', 'TAIWAN_PROXY')
      and trade_value_usd > 0
    group by 1, 2, 3, 4, 5, 6
),

combined_shares as (
    select
        c.*,
        (c.entity_trade_usd / nullif(t.ranked_partners_bilateral_usd, 0)) * 100.0 as entity_share_pct,
        row_number() over (
            partition by c.reporter_country_key, c.ref_year, c.trade_flow_key, c.hs2_code
            order by c.entity_trade_usd desc, c.entity_key asc
        ) as entity_rank
    from combined_partner_annual c
    join annual_totals t
        on c.reporter_country_key = t.reporter_country_key
       and c.ref_year = t.ref_year
       and c.trade_flow_key = t.trade_flow_key
       and c.hs2_code = t.hs2_code
),

agg_combined as (
    select
        reporter_country_key,
        ref_year,
        trade_flow_key,
        hs2_code,
        sum(power(entity_share_pct, 2)) as hhi_china_hk_combined,
        max(case when entity_rank = 1 then entity_share_pct end) as top_1_share_china_hk_combined_pct
    from combined_shares
    group by 1, 2, 3, 4
),

joined as (
    select
        t.*,
        r.active_ranked_partners,
        r.taiwan_490_included_count,
        r.ranked_shares_sum_pct,
        r.hhi_as_reported,
        r.top_1_partner_name,
        r.top_1_partner_share_pct,
        r.top_3_partner_share_pct,
        c.hhi_china_hk_combined,
        c.top_1_share_china_hk_combined_pct
    from annual_totals t
    join agg_as_reported r
        on t.reporter_country_key = r.reporter_country_key
       and t.ref_year = r.ref_year
       and t.trade_flow_key = r.trade_flow_key
       and t.hs2_code = r.hs2_code
    join agg_combined c
        on t.reporter_country_key = c.reporter_country_key
       and t.ref_year = c.ref_year
       and t.trade_flow_key = c.trade_flow_key
       and t.hs2_code = c.hs2_code
),

with_yoy as (
    select
        *,
        lag(is_partial_year) over (
            partition by reporter_country_key, trade_flow_key, hs2_code
            order by ref_year
        ) as prev_year_is_partial,
        lag(hhi_as_reported) over (
            partition by reporter_country_key, trade_flow_key, hs2_code
            order by ref_year
        ) as raw_prev_year_hhi,
        lag(min_classification_code) over (
            partition by reporter_country_key, trade_flow_key, hs2_code
            order by ref_year
        ) as prev_year_min_cls
    from joined
)

select
    concat_ws('|', cast(reporter_country_key as varchar), cast(ref_year as varchar), trade_flow_key, hs2_code) as sourcing_risk_key,
    reporter_country_key,
    ref_year,
    months_reported,
    is_partial_year,
    trade_flow_key,
    flow_name,
    valuation_basis,
    hs2_code,
    industry_key,
    'CHAPTER_LEVEL_HS2_NOT_PRODUCT_LEVEL' as concentration_scope_label,
    'COUNTRY_AND_TAIWAN_PROXY_USD' as ranked_share_denominator_basis,
    'TOTAL_BILATERAL_USD' as excluded_share_denominator_basis,
    total_bilateral_usd,
    ranked_partners_bilateral_usd,
    taiwan_proxy_usd,
    special_or_nes_usd,
    self_usd,
    (special_or_nes_usd / nullif(total_bilateral_usd, 0)) * 100.0 as special_or_nes_share_pct,
    (self_usd / nullif(total_bilateral_usd, 0)) * 100.0 as self_share_pct,
    active_ranked_partners,
    taiwan_490_included_count,
    top_1_partner_name,
    top_1_partner_share_pct,
    top_3_partner_share_pct,
    ranked_shares_sum_pct,
    hhi_as_reported,
    case when hhi_as_reported > 0 then 10000.0 / hhi_as_reported else null end as effective_number_of_partners,
    hhi_china_hk_combined,
    case when hhi_china_hk_combined > 0 then 10000.0 / hhi_china_hk_combined else null end as effective_partners_china_hk_combined,
    top_1_share_china_hk_combined_pct,
    -- Never compare partial years with full years
    case
        when is_partial_year = false and prev_year_is_partial = false
            then hhi_as_reported - raw_prev_year_hhi
        else null
    end as yoy_hhi_change_full_years_only,
    -- Regimes (HS2017 / HS2022 / MIXED and PRE_2023 / POST_2023)
    case
        when min_classification_code = 'H5' and max_classification_code = 'H5' then 'HS2017'
        when min_classification_code = 'H6' and max_classification_code = 'H6' then 'HS2022'
        else 'MIXED'
    end as hs_regime,
    case
        when ref_year < 2023 then 'PRE_2023'
        else 'POST_2023'
    end as partner_basis_regime,
    -- Classification break flag: annual comparison crossing 2022-04 (H5 -> H6) in chapters 30 and 85
    case
        when hs2_code in ('30', '85')
         and (min_classification_code != max_classification_code or (prev_year_min_cls = 'H5' and max_classification_code = 'H6'))
            then true
        else false
    end as classification_break,
    -- Partner basis break flag: confirmed 2023-01 shift (isExtendedPartner2Code False -> True in getDa)
    case
        when ref_year = 2023 then true
        else false
    end as partner_basis_break,
    -- Explicit warning for any comparison against 2021 baseline (including 2021 vs 2025)
    case
        when ref_year = 2021 then null
        when hs2_code in ('30', '85') and ref_year >= 2023
            then 'WARNING: Comparison vs 2021 crosses hs_regime (HS2017->HS2022) AND partner_basis_regime (PRE_2023->POST_2023)'
        when hs2_code in ('30', '85') and ref_year = 2022
            then 'WARNING: Comparison vs 2021 crosses hs_regime (HS2017->MIXED)'
        when ref_year >= 2023
            then 'WARNING: Comparison vs 2021 crosses partner_basis_regime (PRE_2023->POST_2023)'
        else null
    end as regime_comparison_warning_vs_2021
from with_yoy
