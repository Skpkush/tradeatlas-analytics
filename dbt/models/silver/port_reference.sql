-- Silver PortWatch global port & maritime chokepoint reference (2,071 ports + 28 chokepoints)

with ranked as (
    select
        concat_ws('|', facility_type, port_id) as facility_key,
        *,
        row_number() over (
            partition by facility_type, port_id
            order by extracted_at_utc desc, batch_id desc
        ) as rn
    from {{ ref('stg_ref__portwatch_facilities') }}
)

select
    facility_key,
    port_id,
    facility_type,
    port_name,
    country_name,
    country_iso3,
    continent,
    full_name,
    latitude,
    longitude,
    vessel_count_total,
    vessel_count_container,
    vessel_count_dry_bulk,
    vessel_count_general_cargo,
    vessel_count_roro,
    vessel_count_tanker,
    industry_top1,
    industry_top2,
    industry_top3,
    share_country_maritime_import,
    share_country_maritime_export,
    un_locode,
    batch_id,
    record_hash,
    extracted_at_utc
from ranked
where rn = 1
