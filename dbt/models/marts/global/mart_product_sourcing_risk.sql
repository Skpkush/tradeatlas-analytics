-- Gold Mart: India's import concentration by product (HS4), a level finer than mart_sourcing_risk's chapters.
-- In 2023 India began recording where goods were made instead of the last stop (often Hong Kong), so compare years
-- only within one partner_basis_regime.

with imports as (
    select
        a.ref_year,
        a.hs_code,
        a.partner_code,
        c.country_name,
        c.partner_type,
        a.trade_value_usd
    from {{ ref('trade_annual') }} a
    join {{ ref('dim_country') }} c on a.partner_code = c.country_key
    where a.dataset = 'india_imports'
      and a.partner_code != 0
      and a.trade_value_usd > 0
),

ranked as (
    select
        *,
        100.0 * trade_value_usd / sum(trade_value_usd) over (partition by ref_year, hs_code) as share_pct,
        row_number() over (
            partition by ref_year, hs_code order by trade_value_usd desc, partner_code
        ) as supplier_rank
    from imports
    where partner_type in ('COUNTRY', 'TAIWAN_PROXY')
),

all_partners as (
    select ref_year, hs_code, sum(trade_value_usd) as total_imports_usd
    from imports
    group by 1, 2
)

select
    concat_ws('|', cast(r.ref_year as string), r.hs_code) as product_risk_key,
    r.ref_year,
    r.hs_code as hs4_code,
    p.product_name,
    p.product_sector,
    case when r.ref_year < 2023 then 'PRE_2023' else 'POST_2023' end as partner_basis_regime,
    max(t.total_imports_usd) as total_imports_usd,
    count(*) as supplier_count,
    sum(r.share_pct * r.share_pct) as hhi,
    max(case when r.supplier_rank = 1 then r.partner_code end) as top_supplier_key,
    max(case when r.supplier_rank = 1 then r.country_name end) as top_supplier_name,
    max(case when r.supplier_rank = 1 then r.trade_value_usd end) as top_supplier_imports_usd,
    max(case when r.supplier_rank = 1 then r.share_pct end) as top_supplier_share_pct,
    sum(case when r.supplier_rank <= 3 then r.share_pct else 0 end) as top_3_share_pct,
    sum(case when r.partner_code in (156, 344) then r.share_pct else 0 end) as china_hk_share_pct
from ranked r
join {{ ref('product_hs4_map') }} p on r.hs_code = cast(p.hs4_code as string)
join all_partners t on r.ref_year = t.ref_year and r.hs_code = t.hs_code
group by 1, 2, 3, 4, 5, 6
