-- Test: Partial years (is_partial_year = true) MUST NEVER be compared with full years in YoY HHI deltas.

select
    sourcing_risk_key,
    ref_year,
    months_reported,
    is_partial_year,
    yoy_hhi_change_full_years_only
from {{ ref('mart_sourcing_risk') }}
where is_partial_year = true
  and yoy_hhi_change_full_years_only is not null
