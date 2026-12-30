select
    cast(id as string) as hs_code,
    cast(text as string) as hs_description,
    cast(parent as string) as parent_hs_code,
    cast(aggrLevel as integer) as aggr_level,
    cast(isLeaf as boolean) as is_leaf,
    cast(_batch_id as string) as batch_id,
    cast(_record_hash as string) as record_hash,
    cast(_extracted_at_utc as string) as extracted_at_utc
from {{ source('bronze', 'ref_comtrade_hs') }}
