-- Test: HHI (both as_reported and china_hk_combined) MUST be within [0, 10000]
-- and ranked partner shares (COUNTRY + TAIWAN_PROXY) MUST sum to 100% (+/- 0.01%).

select
    sourcing_risk_key,
    hhi_as_reported,
    hhi_china_hk_combined,
    ranked_shares_sum_pct
from {{ ref('mart_sourcing_risk') }}
where hhi_as_reported < 0
   or hhi_as_reported > 10000.01
   or hhi_china_hk_combined < 0
   or hhi_china_hk_combined > 10000.01
   or abs(ranked_shares_sum_pct - 100.0) > 0.01
