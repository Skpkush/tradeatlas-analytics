-- Silver IMF PortWatch daily chokepoint activity (approved domain: maritime)
-- One current row per (chokepoint_id, activity_date); preserves all 21 source fields and batch_id.

with ranked as (
    select
        concat_ws('|', chokepoint_id, cast(activity_date as varchar)) as chokepoint_activity_key,
        *,
        row_number() over (
            partition by chokepoint_id, activity_date
            order by extracted_at_utc desc, batch_id desc
        ) as _rn
    from {{ ref('stg_portwatch__chokepoints') }}
)

select
    chokepoint_activity_key,
    activity_date,
    activity_year,
    activity_month,
    activity_day,
    chokepoint_id,
    chokepoint_name,
    transits_container,
    transits_dry_bulk,
    transits_general_cargo,
    transits_roro,
    transits_tanker,
    transits_cargo,
    transit_count_total,
    capacity_container_tons,
    capacity_dry_bulk_tons,
    capacity_general_cargo_tons,
    capacity_roro_tons,
    capacity_tanker_tons,
    capacity_cargo_tons,
    capacity_total_tons,
    source_object_id,
    batch_id,
    record_hash,
    extracted_at_utc
from ranked
where _rn = 1
