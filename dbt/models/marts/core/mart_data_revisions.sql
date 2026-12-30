-- Gold Mart: every material change a source made to a figure it had already published.
-- Pure rounding differences are excluded.

with trade_monthly_versions as (
    select
        *,
        lag(trade_value_usd) over (partition by trade_business_key order by version_number) as previous_value
    from {{ ref('trade_version_history') }}
),

trade_annual_versions as (
    select
        concat_ws(
            '|', dataset, cast(ref_year as string), cast(reporter_code as string),
            cast(partner_code as string), flow_code, hs_code
        ) as record_key,
        cast(ref_year as string) as period,
        trade_value_usd,
        extracted_at_utc,
        record_hash,
        lag(trade_value_usd) over (
            partition by dataset, ref_year, reporter_code, partner_code, flow_code, hs_code
            order by extracted_at_utc, batch_id
        ) as previous_value
    from {{ ref('stg_comtrade__annual') }}
),

portwatch_versions as (
    select
        'IMF PortWatch chokepoint capacity (tons)' as source_name,
        chokepoint_activity_key as record_key,
        activity_date,
        version_number,
        first_seen_at_utc,
        capacity_total_tons as tons
    from {{ ref('chokepoint_activity_version_history') }}
    union all
    select
        'IMF PortWatch port trade (tons)',
        port_activity_key,
        activity_date,
        version_number,
        first_seen_at_utc,
        import_total_tons + export_total_tons
    from {{ ref('port_activity_version_history') }}
),

portwatch_changes as (
    select
        *,
        lag(tons) over (partition by source_name, record_key order by version_number) as previous_tons
    from portwatch_versions
)

select
    concat_ws('|', 'commodity', commodity_price_key, cast(version_number as string)) as revision_key,
    'World Bank prices' as source_name,
    commodity_price_key as record_key,
    cast(price_month as string) as period,
    prior_price_usd as previous_value,
    benchmark_price_usd as revised_value,
    pct_change as change_pct,
    revision_type,
    first_seen_at_utc as detected_at_utc
from {{ ref('commodity_prices_version_history') }}
where is_material_revision

union all

select
    concat_ws('|', 'trade_monthly', trade_business_key, cast(version_number as string)),
    'UN Comtrade monthly',
    trade_business_key,
    reporting_period,
    previous_value,
    trade_value_usd,
    100.0 * (trade_value_usd - previous_value) / nullif(previous_value, 0),
    'REVISION',
    first_seen_at_utc
from trade_monthly_versions
where version_number > 1 and abs(trade_value_usd - previous_value) >= 1

union all

select
    concat_ws('|', 'trade_annual', record_key, extracted_at_utc),
    'UN Comtrade annual',
    record_key,
    period,
    previous_value,
    trade_value_usd,
    100.0 * (trade_value_usd - previous_value) / nullif(previous_value, 0),
    'REVISION',
    extracted_at_utc
from trade_annual_versions
where abs(trade_value_usd - previous_value) >= 1

union all

select
    concat_ws('|', source_name, record_key, cast(version_number as string)),
    source_name,
    record_key,
    cast(activity_date as string),
    previous_tons,
    tons,
    100.0 * (tons - previous_tons) / nullif(previous_tons, 0),
    'REVISION',
    first_seen_at_utc
from portwatch_changes
-- PortWatch tonnage is an estimate that shifts by a ton or two from rounding alone
where abs(tons - previous_tons) > 2
