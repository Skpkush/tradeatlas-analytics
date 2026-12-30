-- Silver annual trade: the newest version of each (dataset, year, reporter, partner, flow, product).

with ranked as (
    select
        *,
        row_number() over (
            partition by dataset, ref_year, reporter_code, partner_code, flow_code, hs_code
            order by extracted_at_utc desc, batch_id desc
        ) as _rn
    from {{ ref('stg_comtrade__annual') }}
)

select
    concat_ws(
        '|', dataset, cast(ref_year as string), cast(reporter_code as string),
        cast(partner_code as string), flow_code, hs_code
    ) as trade_annual_key,
    dataset,
    ref_year,
    reporter_code,
    partner_code,
    flow_code,
    hs_code,
    classification_code,
    trade_value_usd,
    net_weight_kg,
    batch_id,
    record_hash,
    extracted_at_utc
from ranked
where _rn = 1
