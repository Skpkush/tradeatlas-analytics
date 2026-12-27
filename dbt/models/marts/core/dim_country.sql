-- Gold Dimension: dim_country (role-playing reporter & partner country dimension)

select
    comtrade_code as country_key,
    comtrade_code,
    country_name,
    iso3_code,
    iso2_code,
    partner_type,
    is_reporter,
    is_partner,
    is_group,
    is_world_aggregate,
    effective_from,
    effective_to,
    batch_id
from {{ ref('country_reference') }}
