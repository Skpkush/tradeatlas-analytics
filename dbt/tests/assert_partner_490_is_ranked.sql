-- Test: Partner 490 MUST be classified as TAIWAN_PROXY with display name
-- 'Taiwan (reported as Other Asia, nes)' and MUST be ranked in mart_sourcing_risk for India Ch.85 imports.

with dim_check as (
    select 'dim_country_490_mismatch' as violation
    from {{ ref('dim_country') }}
    where country_key = 490
      and (partner_type != 'TAIWAN_PROXY' or country_name != 'Taiwan (reported as Other Asia, nes)')
),

rank_check as (
    select 'mart_sourcing_risk_490_missing' as violation
    from {{ ref('mart_sourcing_risk') }}
    where reporter_country_key = 699
      and trade_flow_key = 'M'
      and hs2_code = '85'
      and ref_year in (2021, 2025)
      and taiwan_490_included_count != 1
)

select * from dim_check
union all
select * from rank_check
