select
    cast(id as varchar) as hs_code,
    cast(text as varchar) as hs_description,
    cast(parent as varchar) as parent_hs_code,
    cast(aggrLevel as integer) as aggr_level,
    cast(isLeaf as boolean) as is_leaf,
    cast(_batch_id as varchar) as batch_id,
    cast(_record_hash as varchar) as record_hash,
    cast(_extracted_at_utc as varchar) as extracted_at_utc
from read_parquet('{{ var("bronze_dir") }}/reference/comtrade_hs/**/*.parquet', union_by_name=true)
