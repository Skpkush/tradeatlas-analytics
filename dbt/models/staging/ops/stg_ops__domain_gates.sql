-- Latest per-domain Gold gate evaluation written by monitoring/reconciliation.py
select
    cast(domain_name as string) as domain_name,
    cast(gate_status as string) as gate_status,
    cast(total_partitions as bigint) as total_partitions,
    cast(verified as bigint) as verified_partitions,
    cast(not_published as bigint) as not_published_partitions,
    cast(pending as bigint) as pending_partitions,
    cast(blockers as string) as blockers,
    cast(evaluated_at_utc as string) as evaluated_at_utc
from {{ source('bronze', 'ops_domain_gates') }}
