select
    cast(id as integer) as comtrade_code,
    cast(text as varchar) as partner_name,
    cast(PartnerCodeIsoAlpha3 as varchar) as iso3_code,
    cast(PartnerCodeIsoAlpha2 as varchar) as iso2_code,
    cast(isGroup as boolean) as is_group,
    cast(entryEffectiveDate as varchar) as effective_from,
    cast(entryExpiredDate as varchar) as effective_to,
    cast(_batch_id as varchar) as batch_id,
    cast(_record_hash as varchar) as record_hash,
    cast(_extracted_at_utc as varchar) as extracted_at_utc
from read_parquet('{{ var("bronze_dir") }}/reference/comtrade_partners/**/*.parquet', union_by_name=true)
