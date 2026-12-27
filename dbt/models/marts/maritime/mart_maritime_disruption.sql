-- Gold Mart: mart_maritime_disruption (approved domain: maritime)
-- Separates ACUTE_SHOCK (30-day trailing z-score) from STRUCTURAL_DISRUPTION (30-day rolling avg
-- vs. smooth circular day-of-year baseline in 2021-2022, excluding Ever Given 2021-03-23..2021-04-10).
-- Note: AIS-based maritime counts undercount vessels operating with AIS transponders switched off.

with unified as (
    select
        'chokepoint' as facility_type,
        chokepoint_activity_key as maritime_activity_key,
        date_key,
        activity_date,
        cast(extract(year from activity_date) as integer) as cal_year,
        least(cast(extract(dayofyear from activity_date) as integer), 365) as cal_doy,
        chokepoint_key as facility_id,
        chokepoint_name as facility_name,
        'GLOBAL' as scope_iso3,
        transit_count_total as daily_vessel_count,
        transits_tanker as daily_tanker_count,
        capacity_total_tons as daily_volume_tons
    from {{ ref('fct_chokepoint_activity') }}

    union all

    select
        'port' as facility_type,
        port_activity_key as maritime_activity_key,
        date_key,
        activity_date,
        cast(extract(year from activity_date) as integer) as cal_year,
        least(cast(extract(dayofyear from activity_date) as integer), 365) as cal_doy,
        port_key as facility_id,
        port_name as facility_name,
        country_iso3 as scope_iso3,
        port_calls_total as daily_vessel_count,
        port_calls_tanker as daily_tanker_count,
        coalesce(import_total_tons, 0) + coalesce(export_total_tons, 0) as daily_volume_tons
    from {{ ref('fct_port_activity') }}
),

-- Pre-disruption 2021-2022 daily averages by DOY, excluding Ever Given blockage & backlog (2021-03-23..2021-04-10)
doy_raw_baseline as (
    select
        facility_type,
        facility_id,
        cal_doy,
        avg(daily_vessel_count) as doy_raw_avg
    from unified
    where cal_year in (2021, 2022)
      and not (activity_date between cast('2021-03-23' as date) and cast('2021-04-10' as date))
    group by 1, 2, 3
),

-- Smooth circular +-14-day day-of-year baseline (no month-boundary steps)
smooth_doy_baseline as (
    select
        a.facility_type,
        a.facility_id,
        a.cal_doy,
        avg(b.doy_raw_avg) as pre_disruption_baseline_avg_vessels
    from doy_raw_baseline a
    join doy_raw_baseline b
        on a.facility_type = b.facility_type
       and a.facility_id = b.facility_id
       and least(abs(a.cal_doy - b.cal_doy), 365 - abs(a.cal_doy - b.cal_doy)) <= 14
    group by 1, 2, 3
),

with_rolling as (
    select
        u.*,
        b.pre_disruption_baseline_avg_vessels,
        count(u.daily_vessel_count) over (
            partition by u.facility_type, u.facility_id
            order by u.activity_date
            rows between 30 preceding and 1 preceding
        ) as baseline_days_count,
        avg(u.daily_vessel_count) over (
            partition by u.facility_type, u.facility_id
            order by u.activity_date
            rows between 30 preceding and 1 preceding
        ) as trailing_30d_avg_vessels,
        stddev_samp(u.daily_vessel_count) over (
            partition by u.facility_type, u.facility_id
            order by u.activity_date
            rows between 30 preceding and 1 preceding
        ) as trailing_30d_std_vessels,
        avg(u.daily_vessel_count) over (
            partition by u.facility_type, u.facility_id
            order by u.activity_date
            rows between 6 preceding and current row
        ) as rolling_7d_avg_vessels,
        avg(u.daily_vessel_count) over (
            partition by u.facility_type, u.facility_id
            order by u.activity_date
            rows between 29 preceding and current row
        ) as rolling_30d_avg_vessels
    from unified u
    left join smooth_doy_baseline b
        on u.facility_type = b.facility_type
       and u.facility_id = b.facility_id
       and u.cal_doy = b.cal_doy
),

scored as (
    select
        *,
        case
            when baseline_days_count >= 14 and trailing_30d_avg_vessels > 0
                then ((daily_vessel_count - trailing_30d_avg_vessels) / trailing_30d_avg_vessels) * 100.0
            else null
        end as acute_deviation_pct,
        case
            when baseline_days_count >= 14 and trailing_30d_std_vessels > 0
                then (daily_vessel_count - trailing_30d_avg_vessels) / trailing_30d_std_vessels
            else null
        end as acute_z_score,
        case
            when pre_disruption_baseline_avg_vessels is not null and pre_disruption_baseline_avg_vessels > 0
                then ((rolling_7d_avg_vessels - pre_disruption_baseline_avg_vessels) / pre_disruption_baseline_avg_vessels) * 100.0
            else null
        end as rolling_7d_vs_baseline_pct,
        case
            when pre_disruption_baseline_avg_vessels is not null and pre_disruption_baseline_avg_vessels > 0
                then ((rolling_30d_avg_vessels - pre_disruption_baseline_avg_vessels) / pre_disruption_baseline_avg_vessels) * 100.0
            else null
        end as structural_deviation_pct
    from with_rolling
)

select
    concat_ws('|', facility_type, maritime_activity_key) as disruption_key,
    facility_type,
    date_key,
    activity_date,
    facility_id,
    facility_name,
    scope_iso3,
    daily_vessel_count,
    daily_tanker_count,
    daily_volume_tons,
    trailing_30d_avg_vessels,
    trailing_30d_std_vessels,
    acute_deviation_pct,
    acute_z_score,
    case
        when baseline_days_count >= 14
         and trailing_30d_avg_vessels >= 5.0
         and trailing_30d_std_vessels > 0
         and (acute_z_score <= -2.5 or acute_deviation_pct <= -40.0)
            then true
        else false
    end as is_acute_shock,
    pre_disruption_baseline_avg_vessels,
    rolling_7d_avg_vessels,
    rolling_7d_vs_baseline_pct,
    rolling_30d_avg_vessels,
    structural_deviation_pct,
    case
        when cal_year >= 2023
         and pre_disruption_baseline_avg_vessels >= 10.0
         and (structural_deviation_pct <= -25.0 or structural_deviation_pct >= 40.0)
            then true
        else false
    end as is_structural_disruption,
    case
        when cal_year >= 2023 and pre_disruption_baseline_avg_vessels >= 10.0 and structural_deviation_pct <= -25.0
            then 'STRUCTURAL_DROP'
        when cal_year >= 2023 and pre_disruption_baseline_avg_vessels >= 10.0 and structural_deviation_pct >= 40.0
            then 'STRUCTURAL_REROUTING_SURGE'
        else null
    end as structural_disruption_direction,
    'AIS-based counts undercount ships operating with AIS transponders switched off.' as ais_undercounting_note
from scored
