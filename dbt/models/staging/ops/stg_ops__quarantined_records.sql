-- Records rejected by ingestion validation, combined by monitoring/reconciliation.py
select
    cast(source_name as varchar) as source_name,
    cast(batch_id as varchar) as batch_id,
    cast(raw_payload as varchar) as raw_payload,
    cast(quarantine_reason as varchar) as quarantine_reason,
    cast(quarantined_at_utc as varchar) as quarantined_at_utc
from read_parquet('{{ var("bronze_dir") }}/ops/quarantined_records/*.parquet')
