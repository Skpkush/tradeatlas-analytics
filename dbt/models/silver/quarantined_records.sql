-- Silver quarantined records: rows that failed ingestion validation, with the reason. Empty when none were rejected.

select
    source_name,
    batch_id,
    raw_payload,
    quarantine_reason,
    quarantined_at_utc
from {{ ref('stg_ops__quarantined_records') }}
