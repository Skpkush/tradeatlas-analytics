-- Silver India Energy HS4 monthly imports (approved domain: trade_hs4_energy; codes 2701, 2709, 2710, 2711)
-- Bilateral partner rows only (partner_code != 0); strictly separated from HS2 trade_monthly and World totals.

with ranked as (
    select
        *,
        concat_ws(
            '|',
            cast(reporter_code as string),
            cast(partner_code as string),
            cast(partner2_code as string),
            reporting_period,
            flow_code,
            hs_code,
            customs_procedure_code,
            cast(transport_mode_code as string)
        ) as trade_business_key,
        row_number() over (
            partition by
                reporter_code,
                partner_code,
                partner2_code,
                reporting_period,
                flow_code,
                hs_code,
                customs_procedure_code,
                transport_mode_code
            order by extracted_at_utc desc, batch_id desc
        ) as _rn
    from {{ ref('stg_comtrade__trade') }}
    where aggr_level = 4
      and hs_code in ('2701', '2709', '2710', '2711')
      and partner_code != 0
      and flow_code = 'M'
)

select
    trade_business_key,
    reporting_period,
    reporting_month,
    ref_year,
    ref_month,
    reporter_code,
    partner_code,
    partner2_code,
    flow_code,
    hs_code,
    hs2_code,
    case hs_code
        when '2701' then 'Coal (HS 2701)'
        when '2709' then 'Crude Petroleum Oils (HS 2709)'
        when '2710' then 'Refined Petroleum Oils (HS 2710)'
        when '2711' then 'Petroleum Gases / LNG (HS 2711)'
    end as fuel_name,
    aggr_level,
    classification_code,
    customs_procedure_code,
    transport_mode_code,
    trade_value_usd,
    cif_value_usd,
    fob_value_usd,
    net_weight_kg,
    is_net_wgt_estimated,
    gross_weight_kg,
    is_gross_wgt_estimated,
    quantity,
    qty_unit_code,
    qty_unit_abbr,
    is_qty_estimated,
    legacy_estimation_flag,
    is_quantity_missing,
    batch_id,
    record_hash,
    extracted_at_utc
from ranked
where _rn = 1
