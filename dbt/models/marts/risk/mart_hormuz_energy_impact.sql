-- Gold Mart: mart_hormuz_energy_impact (rebuilt by fuel: HS 2701, 2709, 2710, 2711)
-- Compares Mar-Aug 2025 vs Mar-Aug 2026 (MAR_AUG_MAIN) and Jan-Aug 2025 vs Jan-Aug 2026 (JAN_AUG_SECONDARY).
-- Where net_weight_kg coverage >= 80% in both windows, decomposes value change into exact additive
-- customs Price Effect + Quantity Effect via Logarithmic Mean Divisia Index (LMDI), summing to total value change.
-- Keeps Hormuz tanker transits, Indian port tanker imports, and World Bank Brent/LNG prices as context only.
-- Describes observed association only — not causation.

with windows as (
    select 'MAR_AUG_MAIN' as window_type, 3 as start_month, 8 as end_month
    union all
    select 'JAN_AUG_SECONDARY' as window_type, 1 as start_month, 8 as end_month
),

fuel_window_year as (
    select
        w.window_type,
        t.hs_code,
        t.fuel_name,
        t.ref_year,
        sum(t.trade_value_usd) as total_import_usd,
        sum(case when t.net_weight_tons is not null and t.net_weight_tons > 0 then t.trade_value_usd else 0 end) as weight_reported_usd,
        sum(case when t.net_weight_tons is not null and t.net_weight_tons > 0 then t.net_weight_tons else 0 end) as total_net_weight_tons,
        sum(case when t.is_net_wgt_estimated = true then t.trade_value_usd else 0 end) as estimated_weight_usd
    from {{ ref('fct_energy_hs4_imports') }} t
    join windows w
        on t.ref_month between w.start_month and w.end_month
    where t.reporter_country_key = 699
      and t.trade_flow_key = 'M'
      and t.ref_year in (2025, 2026)
    group by 1, 2, 3, 4
),

-- HHI by fuel x window x year (COUNTRY + TAIWAN_PROXY only)
fuel_partner_agg as (
    select
        w.window_type,
        t.hs_code,
        t.ref_year,
        t.partner_country_key,
        sum(t.trade_value_usd) as partner_usd
    from {{ ref('fct_energy_hs4_imports') }} t
    join windows w on t.ref_month between w.start_month and w.end_month
    where t.reporter_country_key = 699
      and t.trade_flow_key = 'M'
      and t.ref_year in (2025, 2026)
      and t.partner_type in ('COUNTRY', 'TAIWAN_PROXY')
      and t.trade_value_usd > 0
    group by 1, 2, 3, 4
),

fuel_ranked_tot as (
    select window_type, hs_code, ref_year, sum(partner_usd) as ranked_usd
    from fuel_partner_agg
    group by 1, 2, 3
),

fuel_hhi as (
    select
        p.window_type,
        p.hs_code,
        p.ref_year,
        sum(power((p.partner_usd / nullif(r.ranked_usd, 0)) * 100.0, 2)) as fuel_hhi
    from fuel_partner_agg p
    join fuel_ranked_tot r
        on p.window_type = r.window_type
       and p.hs_code = r.hs_code
       and p.ref_year = r.ref_year
    group by 1, 2, 3
),

-- Context series (Hormuz tankers, India port tanker imports, World Bank Brent & LNG)
hormuz_ctx as (
    select
        w.window_type,
        cast(extract(year from c.activity_date) as integer) as ref_year,
        avg(c.transits_tanker) as hormuz_avg_daily_tankers,
        sum(c.transits_tanker) as hormuz_total_tanker_transits
    from {{ ref('fct_chokepoint_activity') }} c
    join windows w on extract(month from c.activity_date) between w.start_month and w.end_month
    where c.chokepoint_name = 'Strait of Hormuz'
      and extract(year from c.activity_date) in (2025, 2026)
    group by 1, 2
),

india_port_ctx as (
    select
        w.window_type,
        cast(extract(year from p.activity_date) as integer) as ref_year,
        sum(p.import_tanker_tons) as india_port_tanker_import_tons
    from {{ ref('fct_port_activity') }} p
    join windows w on extract(month from p.activity_date) between w.start_month and w.end_month
    where p.country_iso3 = 'IND'
      and extract(year from p.activity_date) in (2025, 2026)
    group by 1, 2
),

wb_ctx as (
    select
        w.window_type,
        cast(extract(year from p.price_month) as integer) as ref_year,
        avg(case when p.price_benchmark_key = 'Crude oil, Brent' then p.price_analytical end) as avg_brent_usd_bbl,
        avg(case when p.price_benchmark_key = 'Liquefied natural gas, Japan' then p.price_analytical end) as avg_lng_japan_usd_mmbtu
    from {{ ref('fct_commodity_price') }} p
    join windows w on extract(month from p.price_month) between w.start_month and w.end_month
    where extract(year from p.price_month) in (2025, 2026)
    group by 1, 2
),

paired as (
    select
        f25.window_type,
        f25.hs_code,
        f25.fuel_name,
        f25.total_import_usd as value_2025_usd,
        f26.total_import_usd as value_2026_usd,
        f26.total_import_usd - f25.total_import_usd as total_value_change_usd,
        ((f26.total_import_usd - f25.total_import_usd) / nullif(f25.total_import_usd, 0)) * 100.0 as total_value_change_pct,
        (f25.weight_reported_usd / nullif(f25.total_import_usd, 0)) * 100.0 as weight_coverage_2025_pct,
        (f26.weight_reported_usd / nullif(f26.total_import_usd, 0)) * 100.0 as weight_coverage_2026_pct,
        (f25.estimated_weight_usd / nullif(f25.total_import_usd, 0)) * 100.0 as estimated_weight_share_2025_pct,
        (f26.estimated_weight_usd / nullif(f26.total_import_usd, 0)) * 100.0 as estimated_weight_share_2026_pct,
        f25.weight_reported_usd as v0,
        f26.weight_reported_usd as v1,
        f25.total_net_weight_tons as q0_tons,
        f26.total_net_weight_tons as q1_tons,
        f25.weight_reported_usd / nullif(f25.total_net_weight_tons, 0) as unit_value_2025_usd_per_ton,
        f26.weight_reported_usd / nullif(f26.total_net_weight_tons, 0) as unit_value_2026_usd_per_ton,
        h25.fuel_hhi as hhi_2025,
        h26.fuel_hhi as hhi_2026,
        hz25.hormuz_avg_daily_tankers as context_hormuz_tankers_day_2025,
        hz26.hormuz_avg_daily_tankers as context_hormuz_tankers_day_2026,
        ip25.india_port_tanker_import_tons as context_india_port_tanker_tons_2025,
        ip26.india_port_tanker_import_tons as context_india_port_tanker_tons_2026,
        wb25.avg_brent_usd_bbl as context_avg_brent_2025_usd_bbl,
        wb26.avg_brent_usd_bbl as context_avg_brent_2026_usd_bbl,
        wb25.avg_lng_japan_usd_mmbtu as context_avg_lng_2025_usd_mmbtu,
        wb26.avg_lng_japan_usd_mmbtu as context_avg_lng_2026_usd_mmbtu
    from fuel_window_year f25
    join fuel_window_year f26
        on f25.window_type = f26.window_type
       and f25.hs_code = f26.hs_code
       and f25.ref_year = 2025
       and f26.ref_year = 2026
    left join fuel_hhi h25
        on f25.window_type = h25.window_type and f25.hs_code = h25.hs_code and h25.ref_year = 2025
    left join fuel_hhi h26
        on f26.window_type = h26.window_type and f26.hs_code = h26.hs_code and h26.ref_year = 2026
    left join hormuz_ctx hz25 on f25.window_type = hz25.window_type and hz25.ref_year = 2025
    left join hormuz_ctx hz26 on f26.window_type = hz26.window_type and hz26.ref_year = 2026
    left join india_port_ctx ip25 on f25.window_type = ip25.window_type and ip25.ref_year = 2025
    left join india_port_ctx ip26 on f26.window_type = ip26.window_type and ip26.ref_year = 2026
    left join wb_ctx wb25 on f25.window_type = wb25.window_type and wb25.ref_year = 2025
    left join wb_ctx wb26 on f26.window_type = wb26.window_type and wb26.ref_year = 2026
),

decomposed as (
    select
        *,
        (weight_coverage_2025_pct >= 80.0 and weight_coverage_2026_pct >= 80.0 and v0 > 0 and v1 > 0 and q0_tons > 0 and q1_tons > 0) as has_sufficient_weight_coverage,
        (v1 - v0) as weight_covered_value_change_usd,
        -- Logarithmic mean L(v1, v0) = (v1 - v0) / ln(v1 / v0)
        case
            when v0 > 0 and v1 > 0 and abs(v1 - v0) > 1e-6 then (v1 - v0) / ln(v1 / v0)
            when v0 > 0 and v1 > 0 then v0
            else null
        end as lmdi_weight
    from paired
)

select
    concat_ws('|', window_type, hs_code) as hormuz_impact_key,
    window_type,
    hs_code,
    fuel_name,
    'CIF (Cost, Insurance and Freight — typically)' as valuation_basis,
    value_2025_usd,
    value_2026_usd,
    total_value_change_usd,
    total_value_change_pct,
    weight_coverage_2025_pct,
    weight_coverage_2026_pct,
    estimated_weight_share_2025_pct,
    estimated_weight_share_2026_pct,
    has_sufficient_weight_coverage,
    q0_tons as net_weight_2025_tons,
    q1_tons as net_weight_2026_tons,
    ((q1_tons - q0_tons) / nullif(q0_tons, 0)) * 100.0 as quantity_change_pct,
    unit_value_2025_usd_per_ton,
    unit_value_2026_usd_per_ton,
    ((unit_value_2026_usd_per_ton - unit_value_2025_usd_per_ton) / nullif(unit_value_2025_usd_per_ton, 0)) * 100.0 as unit_value_change_pct,
    weight_covered_value_change_usd,
    -- Exact additive LMDI decomposition on weight-covered customs value: price_effect + quantity_effect = weight_covered_value_change
    case
        when has_sufficient_weight_coverage
            then lmdi_weight * ln(unit_value_2026_usd_per_ton / unit_value_2025_usd_per_ton)
        else null
    end as price_effect_usd,
    case
        when has_sufficient_weight_coverage
            then lmdi_weight * ln(q1_tons / q0_tons)
        else null
    end as quantity_effect_usd,
    hhi_2025,
    hhi_2026,
    context_hormuz_tankers_day_2025,
    context_hormuz_tankers_day_2026,
    context_india_port_tanker_tons_2025,
    context_india_port_tanker_tons_2026,
    context_avg_brent_2025_usd_bbl,
    context_avg_brent_2026_usd_bbl,
    context_avg_lng_2025_usd_mmbtu,
    context_avg_lng_2026_usd_mmbtu,
    'OBSERVED_ASSOCIATION_NOT_CAUSATION' as analytical_scope_note,
    'AIS-based maritime counts undercount ships with AIS switched off.' as ais_undercounting_note
from decomposed
