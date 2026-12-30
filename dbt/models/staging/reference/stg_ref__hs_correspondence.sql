select
    cast(sheet_name as string) as sheet_name,
    cast(table_type as string) as table_type,
    cast(hs2022_code as string) as hs2022_code,
    cast(hs2017_code as string) as hs2017_code,
    cast(unsd_relationship as string) as unsd_relationship,
    cast(_batch_id as string) as batch_id,
    cast(_record_hash as string) as record_hash,
    cast(_extracted_at_utc as string) as extracted_at_utc
from {{ source('bronze', 'ref_hs_correspondence') }}
where sheet_name is not null
