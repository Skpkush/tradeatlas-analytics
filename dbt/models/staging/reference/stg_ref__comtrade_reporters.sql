select
    cast(id as integer) as comtrade_code,
    cast(text as varchar) as country_name,
    cast(reporterCodeIsoAlpha3 as varchar) as iso3_code,
    cast(reporterCodeIsoAlpha2 as varchar) as iso2_code,
    cast(entryEffectiveDate as varchar) as effective_from,
    cast(entryExpiredDate as varchar) as effective_to,
    cast(_batch_id as varchar) as batch_id,
    cast(_record_hash as varchar) as record_hash,
    cast(_extracted_at_utc as varchar) as extracted_at_utc
from read_parquet('{{ var("bronze_dir") }}/reference/comtrade_reporters/**/*.parquet', union_by_name=true)
