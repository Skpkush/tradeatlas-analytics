with source as (
    select *
    from {{ source('bronze', 'commodity_prices') }}
),

staged as (
    select
        cast(price_month as date) as price_month,
        cast(raw_period as string) as raw_period,
        cast(commodity_name as string) as commodity_name,
        cast(price_unit as string) as price_unit,
        cast(benchmark_price_usd as double) as benchmark_price_usd,
        cast(_batch_id as string) as batch_id,
        cast(_record_hash as string) as record_hash,
        cast(_extracted_at_utc as string) as extracted_at_utc
    from source
)

select * from staged
