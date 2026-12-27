-- Gold Mart: mart_data_reliability (approved domains observability summary)

select
    'trade_hs2' as domain_name,
    'fct_bilateral_trade' as gold_table_name,
    'APPROVED' as gate_status,
    count(*) as gold_row_count,
    count(distinct batch_id) as distinct_batches,
    min(reporting_month) as min_date,
    max(reporting_month) as max_date,
    (select count(*) from {{ ref('trade_version_history') }} where version_number > 1) as revision_count,
    (select count(*) from {{ ref('quarantined_records') }} where source_name = 'comtrade') as quarantined_row_count
from {{ ref('fct_bilateral_trade') }}

union all

select
    'commodity' as domain_name,
    'fct_commodity_price' as gold_table_name,
    'APPROVED' as gate_status,
    count(*) as gold_row_count,
    count(distinct batch_id) as distinct_batches,
    min(price_month) as min_date,
    max(price_month) as max_date,
    (select count(*) from {{ ref('commodity_prices_version_history') }} where is_material_revision = true) as revision_count,
    (select count(*) from {{ ref('quarantined_records') }} where source_name = 'world_bank') as quarantined_row_count
from {{ ref('fct_commodity_price') }}

union all

select
    'maritime' as domain_name,
    'fct_port_activity' as gold_table_name,
    'APPROVED' as gate_status,
    count(*) as gold_row_count,
    count(distinct batch_id) as distinct_batches,
    min(activity_date) as min_date,
    max(activity_date) as max_date,
    (select count(*) from {{ ref('port_activity_version_history') }} where version_number > 1) as revision_count,
    (select count(*) from {{ ref('quarantined_records') }} where source_name = 'portwatch_port_activity') as quarantined_row_count
from {{ ref('fct_port_activity') }}

union all

select
    'maritime' as domain_name,
    'fct_chokepoint_activity' as gold_table_name,
    'APPROVED' as gate_status,
    count(*) as gold_row_count,
    count(distinct batch_id) as distinct_batches,
    min(activity_date) as min_date,
    max(activity_date) as max_date,
    (select count(*) from {{ ref('chokepoint_activity_version_history') }} where version_number > 1) as revision_count,
    (select count(*) from {{ ref('quarantined_records') }} where source_name = 'portwatch_chokepoint_activity') as quarantined_row_count
from {{ ref('fct_chokepoint_activity') }}
