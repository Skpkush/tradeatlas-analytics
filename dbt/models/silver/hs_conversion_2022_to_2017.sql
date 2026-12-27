-- Silver UNSD HS2022 -> HS2017 Conversion table (1-to-1 lookup unique on hs2022_code)
-- Safe for joining HS2022 trade records without fan-out.

with latest_batch as (
    select max(extracted_at_utc) as max_ts
    from {{ ref('stg_ref__hs_correspondence') }}
    where table_type = 'conversion'
),

ranked as (
    select
        c.sheet_name,
        c.hs2022_code,
        c.hs2017_code,
        left(c.hs2022_code, 2) as hs2_chapter_2022,
        left(c.hs2017_code, 2) as hs2_chapter_2017,
        c.batch_id,
        c.record_hash,
        c.extracted_at_utc,
        row_number() over (
            partition by c.hs2022_code
            order by c.extracted_at_utc desc, c.batch_id desc
        ) as rn
    from {{ ref('stg_ref__hs_correspondence') }} c
    join latest_batch lb on c.extracted_at_utc = lb.max_ts
    where c.table_type = 'conversion'
      and c.hs2022_code is not null
      and c.hs2017_code is not null
)

select
    hs2022_code,
    hs2017_code,
    hs2_chapter_2022,
    hs2_chapter_2017,
    sheet_name,
    batch_id,
    record_hash,
    extracted_at_utc
from ranked
where rn = 1
