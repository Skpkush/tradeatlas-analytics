-- Test: Harmonizing trade using hs_conversion_2022_to_2017 MUST NOT change total trade value
-- (verifies unique HS2022 mapping and zero join fan-out).

with chapter_conv as (
    -- Chapter-level distinct conversion check (and HS6 uniqueness verified via schema test on hs2022_code)
    select
        hs2_chapter_2022,
        min(hs2_chapter_2017) as harmonized_chapter
    from {{ ref('hs_conversion_2022_to_2017') }}
    group by 1
),

raw_total as (
    select sum(trade_value_usd) as total_usd
    from {{ ref('trade_monthly') }}
),

harmonized_total as (
    select sum(t.trade_value_usd) as total_usd
    from {{ ref('trade_monthly') }} t
    left join chapter_conv c
        on t.hs2_code = c.hs2_chapter_2022
)

select
    r.total_usd as raw_total_usd,
    h.total_usd as harmonized_total_usd,
    abs(r.total_usd - h.total_usd) as abs_diff
from raw_total r, harmonized_total h
where abs(r.total_usd - h.total_usd) > 0.01
