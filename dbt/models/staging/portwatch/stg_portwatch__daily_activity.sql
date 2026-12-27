with source as (
    select *
    from read_parquet('{{ var("bronze_dir") }}/portwatch/port_activity/**/*.parquet', union_by_name=true)
),

staged as (
    select
        make_date(cast(year as integer), cast(month as integer), cast(day as integer)) as activity_date,
        cast(year as integer) as activity_year,
        cast(month as integer) as activity_month,
        cast(day as integer) as activity_day,
        cast(portid as varchar) as port_id,
        cast(portname as varchar) as port_name,
        cast(country as varchar) as country_name,
        cast(ISO3 as varchar) as country_iso3,
        cast(portcalls_container as double) as port_calls_container,
        cast(portcalls_dry_bulk as double) as port_calls_dry_bulk,
        cast(portcalls_general_cargo as double) as port_calls_general_cargo,
        cast(portcalls_roro as double) as port_calls_roro,
        cast(portcalls_tanker as double) as port_calls_tanker,
        cast(portcalls_cargo as double) as port_calls_cargo,
        cast(portcalls as double) as port_calls_total,
        cast(import_container as double) as import_container_tons,
        cast(import_dry_bulk as double) as import_dry_bulk_tons,
        cast(import_general_cargo as double) as import_general_cargo_tons,
        cast(import_roro as double) as import_roro_tons,
        cast(import_tanker as double) as import_tanker_tons,
        cast(import_cargo as double) as import_cargo_tons,
        cast(import as double) as import_total_tons,
        cast(export_container as double) as export_container_tons,
        cast(export_dry_bulk as double) as export_dry_bulk_tons,
        cast(export_general_cargo as double) as export_general_cargo_tons,
        cast(export_roro as double) as export_roro_tons,
        cast(export_tanker as double) as export_tanker_tons,
        cast(export_cargo as double) as export_cargo_tons,
        cast(export as double) as export_total_tons,
        cast(ObjectId as bigint) as source_object_id,
        cast(_batch_id as varchar) as batch_id,
        cast(_source_name as varchar) as source_name,
        cast(_record_hash as varchar) as record_hash,
        cast(_extracted_at_utc as varchar) as extracted_at_utc
    from source
)

select * from staged
