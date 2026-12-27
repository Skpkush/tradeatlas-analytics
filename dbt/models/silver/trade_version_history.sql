-- Version history for all observed UN Comtrade HS2 records (bilateral + world)
-- Tracks every distinct _record_hash observed per business key across ingestion batches.

with keyed as (
    select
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
        reporting_period,
        reporter_code,
        partner_code,
        flow_code,
        hs_code,
        aggr_level,
        classification_code,
        trade_value_usd,
        net_weight_kg,
        quantity,
        record_hash,
        batch_id,
        extracted_at_utc
    from {{ ref('stg_comtrade__trade') }}
    where aggr_level = 2
),

distinct_versions as (
    select
        trade_business_key,
        record_hash,
        min(extracted_at_utc) as first_seen_at_utc,
        max(extracted_at_utc) as last_seen_at_utc,
        arg_min(batch_id, extracted_at_utc) as first_batch_id,
        arg_max(batch_id, extracted_at_utc) as latest_batch_id,
        any_value(reporting_period) as reporting_period,
        any_value(reporter_code) as reporter_code,
        any_value(partner_code) as partner_code,
        any_value(flow_code) as flow_code,
        any_value(hs_code) as hs_code,
        any_value(aggr_level) as aggr_level,
        any_value(classification_code) as classification_code,
        any_value(trade_value_usd) as trade_value_usd,
        any_value(net_weight_kg) as net_weight_kg,
        any_value(quantity) as quantity
    from keyed
    group by 1, 2
),

numbered as (
    select
        *,
        row_number() over (
            partition by trade_business_key
            order by first_seen_at_utc asc, record_hash asc
        ) as version_number,
        row_number() over (
            partition by trade_business_key
            order by last_seen_at_utc desc, record_hash desc
        ) = 1 as is_current
    from distinct_versions
)

select * from numbered
