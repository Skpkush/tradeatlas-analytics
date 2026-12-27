-- Test: Strait of Hormuz 2026 MUST be detected as a STRUCTURAL_DROP event in mart_maritime_structural_events.

select 'hormuz_2026_not_detected' as violation
where not exists (
    select 1
    from {{ ref('mart_maritime_structural_events') }}
    where facility_name = 'Strait of Hormuz'
      and structural_disruption_direction = 'STRUCTURAL_DROP'
      and extract(year from last_disrupted_date) = 2026
)
