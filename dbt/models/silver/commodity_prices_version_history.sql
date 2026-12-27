-- Silver World Bank commodity price version history with precision-inferred revision classification.
-- Infers decimal precision per (commodity_name, batch_id) allowing for trailing zeros and half-rounding.
-- Classifies as PRECISION_ROUNDING when new value equals old value rounded to new value's precision
-- (at any % size); classifies all other numeric changes as REVISION with pct_change as a separate column.

with raw_with_precision as (
    select
        commodity_name,
        batch_id,
        case
            when max(case when benchmark_price_usd is not null and abs(benchmark_price_usd - round(benchmark_price_usd, 0)) > 1e-9 then 1 else 0 end) = 0 then 0
            when max(case when benchmark_price_usd is not null and abs(benchmark_price_usd - round(benchmark_price_usd, 1)) > 1e-9 then 1 else 0 end) = 0 then 1
            when max(case when benchmark_price_usd is not null and abs(benchmark_price_usd - round(benchmark_price_usd, 2)) > 1e-9 then 1 else 0 end) = 0 then 2
            when max(case when benchmark_price_usd is not null and abs(benchmark_price_usd - round(benchmark_price_usd, 3)) > 1e-9 then 1 else 0 end) = 0 then 3
            else 4
        end as inferred_decimals
    from {{ ref('stg_worldbank__commodity_prices') }}
    group by 1, 2
),

distinct_versions as (
    select
        concat_ws('|', cast(s.price_month as varchar), s.commodity_name) as commodity_price_key,
        s.price_month,
        s.commodity_name,
        s.record_hash,
        min(s.extracted_at_utc) as first_seen_at_utc,
        max(s.extracted_at_utc) as last_seen_at_utc,
        min(s.batch_id) as first_batch_id,
        max(s.batch_id) as latest_batch_id,
        max(s.price_unit) as price_unit,
        max(s.benchmark_price_usd) as benchmark_price_usd,
        min(p.inferred_decimals) as inferred_decimals
    from {{ ref('stg_worldbank__commodity_prices') }} s
    join raw_with_precision p
        on s.commodity_name = p.commodity_name
       and s.batch_id = p.batch_id
    group by 1, 2, 3, 4
),

ordered as (
    select
        *,
        row_number() over (
            partition by commodity_price_key
            order by first_seen_at_utc asc, record_hash asc
        ) as version_number,
        row_number() over (
            partition by commodity_price_key
            order by last_seen_at_utc desc, record_hash desc
        ) = 1 as is_current,
        lag(benchmark_price_usd) over (
            partition by commodity_price_key
            order by first_seen_at_utc asc, record_hash asc
        ) as prior_price_usd,
        lag(latest_batch_id) over (
            partition by commodity_price_key
            order by first_seen_at_utc asc, record_hash asc
        ) as prior_batch_id,
        lag(inferred_decimals) over (
            partition by commodity_price_key
            order by first_seen_at_utc asc, record_hash asc
        ) as prior_inferred_decimals
    from distinct_versions
)

select
    commodity_price_key,
    price_month,
    commodity_name,
    price_unit,
    benchmark_price_usd,
    prior_price_usd,
    inferred_decimals,
    prior_inferred_decimals,
    case
        when prior_price_usd is not null and benchmark_price_usd is not null and prior_price_usd != 0
            then ((benchmark_price_usd - prior_price_usd) / abs(prior_price_usd)) * 100.0
        else null
    end as pct_change,
    version_number,
    is_current,
    case
        when version_number = 1 then 'INITIAL'
        when prior_price_usd is null and benchmark_price_usd is not null then 'NULL_TO_VALUE'
        when prior_price_usd is not null and benchmark_price_usd is null then 'VALUE_TO_NULL'
        when abs(prior_price_usd - benchmark_price_usd) <= (0.5 * power(10.0, -inferred_decimals)) + 1e-9
            then 'PRECISION_ROUNDING'
        else 'REVISION'
    end as revision_type,
    case
        when version_number = 1 then false
        when (prior_price_usd is null) != (benchmark_price_usd is null) then true
        when abs(prior_price_usd - benchmark_price_usd) > (0.5 * power(10.0, -inferred_decimals)) + 1e-9
            then true
        else false
    end as is_material_revision,
    first_seen_at_utc,
    last_seen_at_utc,
    first_batch_id,
    prior_batch_id,
    latest_batch_id as batch_id,
    record_hash
from ordered
