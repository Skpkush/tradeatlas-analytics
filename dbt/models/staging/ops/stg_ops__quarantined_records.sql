-- Records rejected by ingestion validation, combined by monitoring/reconciliation.py
select
    cast(source_name as string) as source_name,
    cast(batch_id as string) as batch_id,
    cast(raw_payload as string) as raw_payload,
    cast(quarantine_reason as string) as quarantine_reason,
    cast(quarantined_at_utc as string) as quarantined_at_utc
from {{ source('bronze', 'ops_quarantined_records') }}
