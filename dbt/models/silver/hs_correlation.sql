-- Silver UNSD HS2022 <-> HS2017 Correlation table (reference only; many-to-many)
-- Classifies every mapping as 1:1, 1:n, n:1, or n:n. Do NOT join directly to fact tables without aggregation.

with latest_batch as (
    select max(extracted_at_utc) as max_ts
    from {{ ref('stg_ref__hs_correspondence') }}
    where table_type = 'correlation'
),

dedup as (
    select
        c.sheet_name,
        c.hs2022_code,
        c.hs2017_code,
        c.unsd_relationship,
        c.batch_id,
        c.record_hash,
        c.extracted_at_utc,
        row_number() over (
            partition by c.hs2022_code, c.hs2017_code
            order by c.extracted_at_utc desc, c.batch_id desc
        ) as rn
    from {{ ref('stg_ref__hs_correspondence') }} c
    join latest_batch lb on c.extracted_at_utc = lb.max_ts
    where c.table_type = 'correlation'
      and c.hs2022_code is not null
      and c.hs2017_code is not null
),

cur as (select * from dedup where rn = 1),

deg22 as (
    select hs2022_code, count(distinct hs2017_code) as d17
    from cur
    group by 1
),

deg17 as (
    select hs2017_code, count(distinct hs2022_code) as d22
    from cur
    group by 1
)

select
    concat_ws('|', cur.hs2022_code, cur.hs2017_code) as correlation_key,
    cur.sheet_name,
    cur.hs2022_code,
    cur.hs2017_code,
    left(cur.hs2022_code, 2) as hs2_chapter_2022,
    left(cur.hs2017_code, 2) as hs2_chapter_2017,
    case
        when d22.d17 = 1 and d17.d22 = 1 then '1:1'
        when d22.d17 > 1 and d17.d22 = 1 then '1:n'
        when d22.d17 = 1 and d17.d22 > 1 then 'n:1'
        else 'n:n'
    end as mapping_cardinality,
    cur.unsd_relationship,
    cur.batch_id,
    cur.record_hash,
    cur.extracted_at_utc
from cur
join deg22 d22 on cur.hs2022_code = d22.hs2022_code
join deg17 d17 on cur.hs2017_code = d17.hs2017_code
