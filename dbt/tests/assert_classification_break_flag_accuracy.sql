-- Test: classification_break MUST be TRUE for chapters 30 & 85 in 2022-04..2023-03
-- and FALSE for chapter 27 (which has 0 non-1:1 mappings across H5->H6).

select india_trade_key, reporting_period, hs2_code, classification_break
from {{ ref('mart_india_trade') }}
where (
    hs2_code in ('30', '85')
    and reporting_month >= cast('2022-04-01' as date)
    and reporting_month <= cast('2023-03-01' as date)
    and classification_break = false
)
or (
    hs2_code = '27'
    and classification_break = true
)
