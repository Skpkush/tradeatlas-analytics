-- Bronze-to-Silver row reconciliation for UN Comtrade HS2:
-- (bilateral silver rows + world silver rows) MUST equal distinct business keys in Bronze staging.

with bronze_keys as (
    select count(distinct concat_ws(
        '|',
        cast(reporter_code as varchar),
        cast(partner_code as varchar),
        cast(partner2_code as varchar),
        reporting_period,
        flow_code,
        hs_code,
        customs_procedure_code,
        cast(transport_mode_code as varchar)
    )) as expected_rows
    from {{ ref('stg_comtrade__trade') }}
    where aggr_level = 2
),

silver_rows as (
    select
        (select count(*) from {{ ref('trade_monthly') }})
        + (select count(*) from {{ ref('trade_monthly_world_totals') }}) as actual_rows
)

select expected_rows, actual_rows
from bronze_keys, silver_rows
where expected_rows != actual_rows
