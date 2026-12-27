-- Silver HS commodity classification reference (HS2 / HS4 / HS6) joined with industry mapping

with latest_hs as (
    select
        hs_code,
        hs_description,
        parent_hs_code,
        aggr_level,
        is_leaf,
        batch_id,
        record_hash,
        extracted_at_utc,
        row_number() over (partition by hs_code order by extracted_at_utc desc, batch_id desc) as rn
    from {{ ref('stg_ref__comtrade_hs') }}
)

select
    h.hs_code,
    left(h.hs_code, 2) as hs2_code,
    h.hs_description,
    h.parent_hs_code,
    h.aggr_level,
    h.is_leaf,
    m.industry_name,
    coalesce(m.is_mvp_sector, false) as is_mvp_sector,
    h.batch_id,
    h.record_hash,
    h.extracted_at_utc
from latest_hs h
left join {{ ref('dim_industry_hs_map') }} m
    on left(h.hs_code, 2) = cast(m.hs2_code as varchar)
where h.rn = 1
