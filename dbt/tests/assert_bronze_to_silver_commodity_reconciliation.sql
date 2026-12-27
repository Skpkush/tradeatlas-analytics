-- Bronze-to-Silver row reconciliation for World Bank commodity prices

with bronze_keys as (
    select count(distinct concat_ws('|', cast(price_month as varchar), commodity_name)) as expected_rows
    from {{ ref('stg_worldbank__commodity_prices') }}
),

silver_rows as (
    select count(*) as actual_rows
    from {{ ref('commodity_prices') }}
)

select expected_rows, actual_rows
from bronze_keys, silver_rows
where expected_rows != actual_rows
