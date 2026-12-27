-- Silver World Bank monthly commodity prices (approved domain: commodity)
-- Keeps official latest benchmark_price_usd, and provides price_analytical (restoring older
-- higher-precision value ONLY where the latest transition is PRECISION_ROUNDING) + price_source_batch_id.

with current_hist as (
    select *
    from {{ ref('commodity_prices_version_history') }}
    where is_current = true
),

latest_raw as (
    select
        concat_ws('|', cast(price_month as varchar), commodity_name) as commodity_price_key,
        raw_period,
        extracted_at_utc,
        row_number() over (
            partition by price_month, commodity_name
            order by extracted_at_utc desc, batch_id desc
        ) as rn
    from {{ ref('stg_worldbank__commodity_prices') }}
)

select
    h.commodity_price_key,
    h.price_month,
    r.raw_period,
    h.commodity_name,
    h.price_unit,
    h.benchmark_price_usd,
    case
        when h.revision_type = 'PRECISION_ROUNDING' and h.prior_price_usd is not null
            then h.prior_price_usd
        else h.benchmark_price_usd
    end as price_analytical,
    case
        when h.revision_type = 'PRECISION_ROUNDING' and h.prior_batch_id is not null
            then h.prior_batch_id
        else h.batch_id
    end as price_source_batch_id,
    (h.revision_type = 'PRECISION_ROUNDING' and h.prior_price_usd is not null) as is_precision_restored,
    h.revision_type as latest_revision_type,
    h.batch_id,
    h.record_hash,
    r.extracted_at_utc
from current_hist h
join latest_raw r
    on h.commodity_price_key = r.commodity_price_key
   and r.rn = 1
