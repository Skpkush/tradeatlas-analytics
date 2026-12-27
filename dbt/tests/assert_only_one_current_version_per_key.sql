-- Historical integrity: every business key in version history tables MUST have exactly 1 is_current = true row.

select 'trade_version_history' as tbl, trade_business_key as bkey, sum(case when is_current then 1 else 0 end) as cur_cnt
from {{ ref('trade_version_history') }}
group by 1, 2
having sum(case when is_current then 1 else 0 end) != 1

union all

select 'commodity_prices_version_history' as tbl, commodity_price_key as bkey, sum(case when is_current then 1 else 0 end) as cur_cnt
from {{ ref('commodity_prices_version_history') }}
group by 1, 2
having sum(case when is_current then 1 else 0 end) != 1

union all

select 'port_activity_version_history' as tbl, port_activity_key as bkey, sum(case when is_current then 1 else 0 end) as cur_cnt
from {{ ref('port_activity_version_history') }}
group by 1, 2
having sum(case when is_current then 1 else 0 end) != 1

union all

select 'chokepoint_activity_version_history' as tbl, chokepoint_activity_key as bkey, sum(case when is_current then 1 else 0 end) as cur_cnt
from {{ ref('chokepoint_activity_version_history') }}
group by 1, 2
having sum(case when is_current then 1 else 0 end) != 1
