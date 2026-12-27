-- Gold Dimension: dim_port (2,071 global maritime ports from IMF PortWatch)

select
    port_id as port_key,
    port_id,
    port_name,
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
    share_country_maritime_import,
    share_country_maritime_export,
    un_locode,
    batch_id
from {{ ref('port_reference') }}
where facility_type = 'port'
