-- Gold Mart: mart_maritime_structural_events
-- Smooth day-of-year baseline (Ever Given excluded), backdated event_start_date vs detected_date,
-- and 28-consecutive-day recovery rule (eliminating spurious month-boundary recoveries).

with dataset_max as (
    select
        facility_type,
        max(activity_date) as max_dataset_date
    from {{ ref('mart_maritime_disruption') }}
    group by 1
),

-- Disrupted days only; bridge gaps <= 28 days so recovery requires 28 consecutive days near baseline
disrupted_days as (
    select
        facility_type,
        facility_id,
        facility_name,
        structural_disruption_direction,
        activity_date,
        structural_deviation_pct,
        daily_vessel_count,
        pre_disruption_baseline_avg_vessels,
        lag(activity_date) over (
            partition by facility_type, facility_id, structural_disruption_direction
            order by activity_date
        ) as prev_disrupted_date
    from {{ ref('mart_maritime_disruption') }}
    where facility_type = 'chokepoint'
      and is_structural_disruption = true
),

islands as (
    select
        *,
        sum(
            case
                when prev_disrupted_date is null
                  or {{ dbt.datediff('prev_disrupted_date', 'activity_date', 'day') }} > 28
                    then 1
                else 0
            end
        ) over (
            partition by facility_type, facility_id, structural_disruption_direction
            order by activity_date
            rows between unbounded preceding and current row
        ) as island_id
    from disrupted_days
),

raw_events as (
    select
        i.facility_type,
        i.facility_id,
        i.facility_name,
        i.structural_disruption_direction,
        i.island_id,
        min(i.activity_date) as detected_date,
        max(i.activity_date) as last_disrupted_date,
        count(*) as disrupted_day_count,
        case
            when i.structural_disruption_direction = 'STRUCTURAL_DROP'
                then min(i.structural_deviation_pct)
            else max(i.structural_deviation_pct)
        end as max_depth_pct,
        avg(i.structural_deviation_pct) as avg_deviation_pct,
        avg(i.daily_vessel_count) as avg_daily_vessels_during_event,
        avg(i.pre_disruption_baseline_avg_vessels) as avg_pre_disruption_baseline,
        m.max_dataset_date
    from islands i
    join dataset_max m on i.facility_type = m.facility_type
    group by 1, 2, 3, 4, 5, m.max_dataset_date
    having count(*) >= 14
),

-- Backdate event_start_date up to 30 days before detected_date to the first day of sustained 7-day deviation
backdated as (
    select
        e.*,
        coalesce(
            min(d.activity_date),
            e.detected_date
        ) as event_start_date
    from raw_events e
    left join {{ ref('mart_maritime_disruption') }} d
        on e.facility_type = d.facility_type
       and e.facility_id = d.facility_id
       and d.activity_date between (e.detected_date - interval '30' day) and e.detected_date
       and (
           (e.structural_disruption_direction = 'STRUCTURAL_DROP' and d.rolling_7d_vs_baseline_pct <= -20.0)
           or (e.structural_disruption_direction = 'STRUCTURAL_REROUTING_SURGE' and d.rolling_7d_vs_baseline_pct >= 30.0)
       )
    group by
        e.facility_type, e.facility_id, e.facility_name, e.structural_disruption_direction,
        e.island_id, e.detected_date, e.last_disrupted_date, e.disrupted_day_count,
        e.max_depth_pct, e.avg_deviation_pct, e.avg_daily_vessels_during_event,
        e.avg_pre_disruption_baseline, e.max_dataset_date
)

select
    concat_ws('|', facility_id, cast(detected_date as string)) as structural_event_key,
    facility_type,
    facility_id,
    facility_name,
    structural_disruption_direction,
    event_start_date,
    detected_date,
    last_disrupted_date,
    cast({{ dbt.datediff('event_start_date', 'last_disrupted_date', 'day') }} as integer) + 1 as duration_days,
    max_depth_pct,
    avg_deviation_pct,
    avg_daily_vessels_during_event,
    avg_pre_disruption_baseline,
    (last_disrupted_date >= max_dataset_date - interval '28' day) as is_ongoing,
    case
        when last_disrupted_date >= max_dataset_date - interval '28' day then null
        else cast(last_disrupted_date + interval '1' day as date)
    end as recovery_date,
    case
        when last_disrupted_date >= max_dataset_date - interval '28' day then 'ONGOING'
        else 'RECOVERED'
    end as event_status,
    'AIS-based counts undercount ships operating with AIS transponders switched off.' as ais_undercounting_note
from backdated
