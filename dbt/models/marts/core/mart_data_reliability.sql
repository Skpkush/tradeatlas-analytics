-- Gold Mart: mart_data_reliability (observability summary per published fact)
-- gate_status comes from the coverage registry evaluation (monitoring/reconciliation.py), never a literal.

with facts as (
    select
        'trade_hs2' as domain_name,
        'fct_bilateral_trade' as gold_table_name,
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
        count(*) as gold_row_count,
        count(distinct batch_id) as distinct_batches,
        min(activity_date) as min_date,
        max(activity_date) as max_date,
        (select count(*) from {{ ref('mart_data_revisions') }} where source_name = 'IMF PortWatch port trade (tons)') as revision_count,
        (select count(*) from {{ ref('quarantined_records') }} where source_name = 'portwatch_port_activity') as quarantined_row_count
    from {{ ref('fct_port_activity') }}

    union all

    select
        'maritime' as domain_name,
        'fct_chokepoint_activity' as gold_table_name,
        count(*) as gold_row_count,
        count(distinct batch_id) as distinct_batches,
        min(activity_date) as min_date,
        max(activity_date) as max_date,
        (select count(*) from {{ ref('mart_data_revisions') }} where source_name = 'IMF PortWatch chokepoint capacity (tons)') as revision_count,
        (select count(*) from {{ ref('quarantined_records') }} where source_name = 'portwatch_chokepoint_activity') as quarantined_row_count
    from {{ ref('fct_chokepoint_activity') }}

    union all

    select
        'trade_annual' as domain_name,
        'trade_annual' as gold_table_name,
        count(*) as gold_row_count,
        count(distinct batch_id) as distinct_batches,
        make_date(min(ref_year), 1, 1) as min_date,
        make_date(max(ref_year), 12, 31) as max_date,
        (select count(*) from {{ ref('mart_data_revisions') }} where source_name = 'UN Comtrade annual') as revision_count,
        (select count(*) from {{ ref('quarantined_records') }} where source_name = 'comtrade_annual') as quarantined_row_count
    from {{ ref('trade_annual') }}
)

select
    f.domain_name,
    f.gold_table_name,
    coalesce(g.gate_status, 'NOT_EVALUATED') as gate_status,
    f.gold_row_count,
    f.distinct_batches,
    f.min_date,
    f.max_date,
    f.revision_count,
    f.quarantined_row_count
from facts f
left join {{ ref('stg_ops__domain_gates') }} g
    on f.domain_name = g.domain_name
