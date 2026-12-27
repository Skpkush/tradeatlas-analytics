-- Gold Fact: fct_bilateral_trade (approved domain: trade_hs2 only; HS4/HS6 blocked)
-- Declared grain: 1 row per trade_business_key (reporter x partner x partner2 x period x flow x hs_code x customs x mot).
-- Bilateral partners only (partner_code != 0). Explicitly carries valuation_basis (CIF vs FOB), aggr_level, and classification_code.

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
    f.flow_name,
    f.valuation_basis,
    t.hs_code,
    t.hs2_code,
    h.industry_name as industry_key,
    t.aggr_level,
    t.classification_code as hs_classification_key,
    t.customs_procedure_code,
    t.transport_mode_code,
    t.trade_value_usd,
    t.cif_value_usd,
    t.fob_value_usd,
    t.net_weight_kg,
    t.is_net_wgt_estimated,
    t.gross_weight_kg,
    t.is_gross_wgt_estimated,
    t.quantity,
    t.qty_unit_code,
    t.is_qty_estimated,
    t.legacy_estimation_flag,
    t.is_quantity_missing,
    t.batch_id,
    t.record_hash
from {{ ref('trade_monthly') }} t
join {{ ref('dim_date') }} d
    on t.reporting_month = d.date_day
join {{ ref('dim_country') }} p
    on t.partner_code = p.country_key
join {{ ref('dim_trade_flow') }} f
    on t.flow_code = f.trade_flow_key
left join {{ ref('hs_reference') }} h
    on t.hs_code = h.hs_code
where t.aggr_level = 2
