with source as (
    select *
    from read_parquet('{{ var("bronze_dir") }}/commodity_prices/**/*.parquet', union_by_name=true)
),

staged as (
    select
        cast(price_month as date) as price_month,
        cast(raw_period as varchar) as raw_period,
        cast(commodity_name as varchar) as commodity_name,
        cast(price_unit as varchar) as price_unit,
        cast(benchmark_price_usd as double) as benchmark_price_usd,
        cast(_batch_id as varchar) as batch_id,
        cast(_record_hash as varchar) as record_hash,
        cast(_extracted_at_utc as varchar) as extracted_at_utc
    from source
)

select * from staged
