-- Fails if World (partner_code = 0) leaks into bilateral trade_monthly
-- OR if any bilateral partner leaks into trade_monthly_world_totals.

select 'world_in_bilateral' as violation, trade_business_key
from {{ ref('trade_monthly') }}
where partner_code = 0

union all

select 'bilateral_in_world' as violation, trade_business_key
from {{ ref('trade_monthly_world_totals') }}
where partner_code != 0
