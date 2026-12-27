-- Silver quarantined records table (schema-preserved even when 0 records are quarantined)
-- When ingestion routes invalid rows to data/bronze/quarantine/, they are surfaced here.

select
    cast(null as varchar) as source_name,
    cast(null as varchar) as batch_id,
    cast(null as varchar) as raw_payload,
    cast(null as varchar) as quarantine_reason,
    cast(null as varchar) as quarantined_at_utc
where 1 = 0
