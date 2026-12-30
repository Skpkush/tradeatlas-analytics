-- IMF renumbers ObjectId between downloads, so record_hash covers the published values only
{% set payload = [
    'year',
    'month',
    'day',
    'portid',
    'portname',
    'n_container',
    'n_dry_bulk',
    'n_general_cargo',
    'n_roro',
    'n_tanker',
    'n_cargo',
    'n_total',
    'capacity_container',
    'capacity_dry_bulk',
    'capacity_general_cargo',
    'capacity_roro',
    'capacity_tanker',
    'capacity_cargo',
    'capacity',
] %}

with source as (
    select *
    from {{ source('bronze', 'portwatch_chokepoint_activity') }}
),

staged as (
    select
        make_date(cast(year as integer), cast(month as integer), cast(day as integer)) as activity_date,
        cast(year as integer) as activity_year,
        cast(month as integer) as activity_month,
        cast(day as integer) as activity_day,
        cast(portid as string) as chokepoint_id,
        cast(portname as string) as chokepoint_name,
        cast(n_container as double) as transits_container,
        cast(n_dry_bulk as double) as transits_dry_bulk,
        cast(n_general_cargo as double) as transits_general_cargo,
        cast(n_roro as double) as transits_roro,
        cast(n_tanker as double) as transits_tanker,
        cast(n_cargo as double) as transits_cargo,
        cast(n_total as double) as transit_count_total,
        cast(capacity_container as double) as capacity_container_tons,
        cast(capacity_dry_bulk as double) as capacity_dry_bulk_tons,
        cast(capacity_general_cargo as double) as capacity_general_cargo_tons,
        cast(capacity_roro as double) as capacity_roro_tons,
        cast(capacity_tanker as double) as capacity_tanker_tons,
        cast(capacity_cargo as double) as capacity_cargo_tons,
        cast(capacity as double) as capacity_total_tons,
        cast(ObjectId as bigint) as source_object_id,
        cast(_batch_id as string) as batch_id,
        cast(_source_name as string) as source_name,
        {{ content_hash(payload) }} as record_hash,
        cast(_extracted_at_utc as string) as extracted_at_utc
    from source
)

select * from staged
