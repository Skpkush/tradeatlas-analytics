-- Silver IMF PortWatch daily port activity (approved domain: maritime)
-- One current row per (port_id, activity_date); preserves all 30 source fields and batch_id.

with ranked as (
    select
        concat_ws('|', port_id, cast(activity_date as varchar)) as port_activity_key,
        *,
        row_number() over (
            partition by port_id, activity_date
            order by extracted_at_utc desc, batch_id desc
        ) as _rn
    from {{ ref('stg_portwatch__daily_activity') }}
)

select
    port_activity_key,
    activity_date,
    activity_year,
    activity_month,
    activity_day,
    port_id,
    port_name,
    country_name,
    country_iso3,
    port_calls_container,
    port_calls_dry_bulk,
    port_calls_general_cargo,
    port_calls_roro,
    port_calls_tanker,
    port_calls_cargo,
    port_calls_total,
    import_container_tons,
    import_dry_bulk_tons,
    import_general_cargo_tons,
    import_roro_tons,
    import_tanker_tons,
    import_cargo_tons,
    import_total_tons,
    export_container_tons,
    export_dry_bulk_tons,
    export_general_cargo_tons,
    export_roro_tons,
    export_tanker_tons,
    export_cargo_tons,
    export_total_tons,
    source_object_id,
    batch_id,
    record_hash,
    extracted_at_utc
from ranked
where _rn = 1
