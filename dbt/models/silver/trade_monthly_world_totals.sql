-- Silver World total monthly trade rows (partner_code = 0)
-- Kept strictly separate from bilateral partner rows to prevent double counting.

with ranked as (
    select
        *,
        concat_ws(
            '|',
            cast(reporter_code as varchar),
            cast(partner_code as varchar),
            cast(partner2_code as varchar),
            reporting_period,
            flow_code,
            hs_code,
            customs_procedure_code,
            cast(transport_mode_code as varchar)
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
    where aggr_level = 2
      and partner_code = 0
)

select
    trade_business_key,
    reporting_period,
    reporting_month,
    ref_year,
    ref_month,
    reporter_code,
    reporter_iso,
    reporter_desc,
    partner_code,
    partner_desc,
    flow_code,
    flow_desc,
    hs_code,
    hs2_code,
    cmd_desc,
    aggr_level,
    classification_code,
    is_original_classification,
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
    is_qty_estimated,
    legacy_estimation_flag,
    is_quantity_missing,
    batch_id,
    record_hash,
    extracted_at_utc
from ranked
where _rn = 1
