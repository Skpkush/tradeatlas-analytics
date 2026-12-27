-- Test: No RECOVERED structural maritime event may recover on day 1 of a month
-- (verifies smooth day-of-year baseline + 28-day recovery eliminated month-change artifacts).

select
    structural_event_key,
    facility_name,
    event_start_date,
    detected_date,
    recovery_date
from {{ ref('mart_maritime_structural_events') }}
where event_status = 'RECOVERED'
  and extract(day from recovery_date) = 1
