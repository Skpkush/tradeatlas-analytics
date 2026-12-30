select
    cast(id as integer) as comtrade_code,
    cast(text as string) as partner_name,
    cast(PartnerCodeIsoAlpha3 as string) as iso3_code,
    cast(PartnerCodeIsoAlpha2 as string) as iso2_code,
    cast(isGroup as boolean) as is_group,
    cast(entryEffectiveDate as string) as effective_from,
    cast(entryExpiredDate as string) as effective_to,
    cast(_batch_id as string) as batch_id,
    cast(_record_hash as string) as record_hash,
    cast(_extracted_at_utc as string) as extracted_at_utc
from {{ source('bronze', 'ref_comtrade_partners') }}
