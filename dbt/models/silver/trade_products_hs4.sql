-- Silver India monthly trade for every HS4 product in chapters 27, 30 and 85, imports and exports.
-- World totals (partner_code = 0) are kept and flagged, so partner rows can be checked against them.

with ranked as (
    select
        *,
        row_number() over (
            partition by reporter_code, partner_code, partner2_code, reporting_period, flow_code, hs_code,
                customs_procedure_code, transport_mode_code
            order by extracted_at_utc desc, batch_id desc
        ) as _rn
    from {{ ref('stg_comtrade__trade') }}
    where aggr_level = 4
      and hs2_code in ('27', '30', '85')
)

select
    concat_ws(
        '|', cast(reporter_code as string), cast(partner_code as string), cast(partner2_code as string),
        reporting_period, flow_code, hs_code, customs_procedure_code, cast(transport_mode_code as string)
    ) as trade_business_key,
    reporting_period,
    reporting_month,
    ref_year,
    ref_month,
    reporter_code,
    partner_code,
    partner_code = 0 as is_world_total,
    flow_code,
    hs_code as hs4_code,
    hs2_code,
    classification_code,
    trade_value_usd,
    net_weight_kg,
    is_net_wgt_estimated,
    batch_id,
    record_hash,
    extracted_at_utc
from ranked
where _rn = 1
