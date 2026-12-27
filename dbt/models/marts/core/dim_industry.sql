-- Gold Dimension: dim_industry (conformed sector dimension mapped to HS2 chapters)

select
    industry_name as industry_key,
    industry_name,
    min(cast(hs2_code as varchar)) as primary_hs2_code,
    count(distinct hs2_code) as mapped_hs2_chapter_count,
    max(case when is_mvp_sector then 1 else 0 end) = 1 as is_mvp_sector
from {{ ref('dim_industry_hs_map') }}
group by 1, 2
