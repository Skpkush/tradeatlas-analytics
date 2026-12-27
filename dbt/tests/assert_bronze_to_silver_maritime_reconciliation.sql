-- Bronze-to-Silver row reconciliation for IMF PortWatch ports & chokepoints

with port_check as (
    select
        'port_activity' as dataset,
        (select count(distinct concat_ws('|', port_id, cast(activity_date as varchar)))
         from {{ ref('stg_portwatch__daily_activity') }}) as expected_rows,
        (select count(*) from {{ ref('port_activity') }}) as actual_rows
),

choke_check as (
    select
        'chokepoint_activity' as dataset,
        (select count(distinct concat_ws('|', chokepoint_id, cast(activity_date as varchar)))
         from {{ ref('stg_portwatch__chokepoints') }}) as expected_rows,
        (select count(*) from {{ ref('chokepoint_activity') }}) as actual_rows
)

select * from port_check where expected_rows != actual_rows
union all
select * from choke_check where expected_rows != actual_rows
