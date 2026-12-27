-- Gold Fact: fct_energy_hs4_imports (approved domain: trade_hs4_energy; HS 2701, 2709, 2710, 2711)
-- Declared grain: 1 row per trade_business_key (bilateral partners only; CIF valuation).

select
    t.trade_business_key,
    d.date_key,
    t.reporting_period,
    t.reporting_month,
    t.ref_year,
    t.ref_month,
    t.reporter_code as reporter_country_key,
    t.partner_code as partner_country_key,
    case
        when t.partner_code = t.reporter_code then 'SELF'
        else p.partner_type
    end as partner_type,
    p.country_name as partner_country_name,
    p.iso3_code as partner_iso3,
    t.flow_code as trade_flow_key,
    f.valuation_basis,
    t.hs_code,
    t.hs2_code,
    t.fuel_name,
    t.aggr_level,
    t.classification_code as hs_classification_key,
    t.trade_value_usd,
    t.net_weight_kg,
    case when t.net_weight_kg is not null and t.net_weight_kg > 0 then t.net_weight_kg / 1000.0 else null end as net_weight_tons,
    t.is_net_wgt_estimated,
    t.legacy_estimation_flag,
    t.is_quantity_missing,
    t.batch_id,
    t.record_hash
from {{ ref('trade_energy_hs4') }} t
join {{ ref('dim_date') }} d
    on t.reporting_month = d.date_day
join {{ ref('dim_country') }} p
    on t.partner_code = p.country_key
join {{ ref('dim_trade_flow') }} f
    on t.flow_code = f.trade_flow_key
