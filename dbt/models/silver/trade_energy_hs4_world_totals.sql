-- Silver World total rows (partner_code = 0) for Energy HS4 (2701, 2709, 2710, 2711)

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
      and partner_code = 0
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
    flow_code,
    hs_code,
    aggr_level,
    classification_code,
    trade_value_usd,
    net_weight_kg,
    is_net_wgt_estimated,
    legacy_estimation_flag,
    batch_id,
    record_hash,
    extracted_at_utc
from ranked
where _rn = 1
