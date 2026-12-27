-- Version history for IMF PortWatch daily chokepoint activity

with distinct_versions as (
    select
        concat_ws('|', chokepoint_id, cast(activity_date as varchar)) as chokepoint_activity_key,
        chokepoint_id,
        activity_date,
        record_hash,
        min(extracted_at_utc) as first_seen_at_utc,
        max(extracted_at_utc) as last_seen_at_utc,
        arg_min(batch_id, extracted_at_utc) as first_batch_id,
        arg_max(batch_id, extracted_at_utc) as batch_id,
        any_value(transit_count_total) as transit_count_total,
        any_value(capacity_total_tons) as capacity_total_tons
    from {{ ref('stg_portwatch__chokepoints') }}
    group by 1, 2, 3, 4
)

select
    *,
    row_number() over (
        partition by chokepoint_activity_key
        order by first_seen_at_utc asc, record_hash asc
    ) as version_number,
    row_number() over (
        partition by chokepoint_activity_key
        order by last_seen_at_utc desc, record_hash desc
    ) = 1 as is_current
from distinct_versions
