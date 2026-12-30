{{ config(materialized='incremental', unique_key='port_activity_key', on_schema_change='fail') }}
-- Gold Fact: fct_port_activity (approved domain: maritime)
-- Incremental: only days that are new, or whose source values changed, are rewritten.
-- Declared grain: 1 row per port_activity_key (port_id x activity_date).

select
    p.port_activity_key,
    d.date_key,
    p.activity_date,
    p.port_id as port_key,
    p.port_name,
    p.country_iso3,
    p.port_calls_container,
    p.port_calls_dry_bulk,
    p.port_calls_general_cargo,
    p.port_calls_roro,
    p.port_calls_tanker,
    p.port_calls_cargo,
    p.port_calls_total,
    p.import_container_tons,
    p.import_dry_bulk_tons,
    p.import_general_cargo_tons,
    p.import_roro_tons,
    p.import_tanker_tons,
    p.import_cargo_tons,
    p.import_total_tons,
    p.export_container_tons,
    p.export_dry_bulk_tons,
    p.export_general_cargo_tons,
    p.export_roro_tons,
    p.export_tanker_tons,
    p.export_cargo_tons,
    p.export_total_tons,
    p.batch_id,
    p.record_hash
from {{ ref('port_activity') }} p
join {{ ref('dim_date') }} d
    on p.activity_date = d.date_day
{% if is_incremental() %}
left join {{ this }} existing
    on p.port_activity_key = existing.port_activity_key and p.record_hash = existing.record_hash
where existing.port_activity_key is null
{% endif %}
