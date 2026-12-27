-- Gold Dimension: dim_chokepoint (28 global maritime chokepoints from IMF PortWatch)

select
    port_id as chokepoint_key,
    port_id as chokepoint_id,
    port_name as chokepoint_name,
    country_name,
    country_iso3,
    continent,
    full_name,
    latitude,
    longitude,
    vessel_count_total,
    industry_top1,
    industry_top2,
    industry_top3,
    batch_id
from {{ ref('port_reference') }}
where facility_type = 'chokepoint'
