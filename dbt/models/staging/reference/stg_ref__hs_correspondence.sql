select
    cast(sheet_name as varchar) as sheet_name,
    cast(table_type as varchar) as table_type,
    cast(hs2022_code as varchar) as hs2022_code,
    cast(hs2017_code as varchar) as hs2017_code,
    cast(unsd_relationship as varchar) as unsd_relationship,
    cast(_batch_id as varchar) as batch_id,
    cast(_record_hash as varchar) as record_hash,
    cast(_extracted_at_utc as varchar) as extracted_at_utc
from read_parquet('{{ var("bronze_dir") }}/reference/hs_correspondence/**/*.parquet', union_by_name=true)
where sheet_name is not null
