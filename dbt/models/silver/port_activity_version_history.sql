-- Version history for IMF PortWatch daily port activity

with distinct_versions as (
    select
        concat_ws('|', port_id, cast(activity_date as varchar)) as port_activity_key,
        port_id,
        activity_date,
        record_hash,
        min(extracted_at_utc) as first_seen_at_utc,
        max(extracted_at_utc) as last_seen_at_utc,
        arg_min(batch_id, extracted_at_utc) as first_batch_id,
        arg_max(batch_id, extracted_at_utc) as batch_id,
        any_value(port_calls_total) as port_calls_total,
        any_value(import_total_tons) as import_total_tons,
        any_value(export_total_tons) as export_total_tons
    from {{ ref('stg_portwatch__daily_activity') }}
    group by 1, 2, 3, 4
)

select
    *,
    row_number() over (
        partition by port_activity_key
        order by first_seen_at_utc asc, record_hash asc
    ) as version_number,
    row_number() over (
        partition by port_activity_key
        order by last_seen_at_utc desc, record_hash desc
    ) = 1 as is_current
from distinct_versions
