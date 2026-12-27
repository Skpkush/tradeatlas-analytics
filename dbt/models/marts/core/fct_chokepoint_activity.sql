-- Gold Fact: fct_chokepoint_activity (approved domain: maritime)
-- Declared grain: 1 row per chokepoint_activity_key (chokepoint_id x activity_date).

select
    c.chokepoint_activity_key,
    d.date_key,
    c.activity_date,
    c.chokepoint_id as chokepoint_key,
    c.chokepoint_name,
    c.transits_container,
    c.transits_dry_bulk,
    c.transits_general_cargo,
    c.transits_roro,
    c.transits_tanker,
    c.transits_cargo,
    c.transit_count_total,
    c.capacity_container_tons,
    c.capacity_dry_bulk_tons,
    c.capacity_general_cargo_tons,
    c.capacity_roro_tons,
    c.capacity_tanker_tons,
    c.capacity_cargo_tons,
    c.capacity_total_tons,
    c.batch_id,
    c.record_hash
from {{ ref('chokepoint_activity') }} c
join {{ ref('dim_date') }} d
    on c.activity_date = d.date_day
