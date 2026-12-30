-- Gold Mart: countries that could replace part of India's largest supplier of each product.
-- Spare exports = what a country sells to everyone except India. It shows scale, not free capacity,
-- price, quality or willingness to sell.
-- India's side is its latest year. Countries report at different speeds, so each exporter's figures come from its own
-- latest report, at most two years older (supplier_ref_year), instead of dropping late reporters such as Viet Nam.

with latest_need as (
    select *
    from {{ ref('mart_product_sourcing_risk') }} r
    where r.ref_year = (select max(ref_year) from {{ ref('mart_product_sourcing_risk') }})
),

exporters as (
    select
        a.hs_code,
        a.reporter_code,
        a.ref_year,
        a.trade_value_usd as world_exports_usd,
        row_number() over (partition by a.hs_code, a.reporter_code order by a.ref_year desc) as recency
    from {{ ref('trade_annual') }} a
    join latest_need n
        on a.hs_code = n.hs4_code
       and a.ref_year between n.ref_year - 2 and n.ref_year
    where a.dataset = 'world_exporters' and a.partner_code = 0 and a.trade_value_usd > 0
),

india_imports as (
    select ref_year, hs_code, partner_code, trade_value_usd
    from {{ ref('trade_annual') }}
    where dataset = 'india_imports' and partner_code != 0
),

sales_to_india as (
    select ref_year, hs_code, reporter_code, trade_value_usd
    from {{ ref('trade_annual') }}
    where dataset = 'mirror_exports' and partner_code = 699
),

candidates as (
    select
        n.ref_year,
        e.ref_year as supplier_ref_year,
        e.hs_code,
        n.product_name,
        n.product_sector,
        e.reporter_code as supplier_key,
        c.country_name as supplier_name,
        n.top_supplier_key,
        n.top_supplier_name,
        n.top_supplier_share_pct,
        n.top_supplier_imports_usd,
        e.world_exports_usd,
        coalesce(i_now.trade_value_usd, 0) as india_imports_usd,
        -- Use the larger of the two countries' figures, so spare exports are not overstated
        greatest(
            e.world_exports_usd - greatest(coalesce(i_then.trade_value_usd, 0), coalesce(s.trade_value_usd, 0)), 0
        ) as spare_exports_usd
    from exporters e
    join latest_need n on e.hs_code = n.hs4_code
    join {{ ref('dim_country') }} c on e.reporter_code = c.country_key
    left join india_imports i_now
        on e.hs_code = i_now.hs_code and n.ref_year = i_now.ref_year and e.reporter_code = i_now.partner_code
    left join india_imports i_then
        on e.hs_code = i_then.hs_code and e.ref_year = i_then.ref_year and e.reporter_code = i_then.partner_code
    left join sales_to_india s
        on e.hs_code = s.hs_code and e.ref_year = s.ref_year and e.reporter_code = s.reporter_code
    where e.recency = 1
      and c.partner_type in ('COUNTRY', 'TAIWAN_PROXY')
      and e.reporter_code != n.top_supplier_key
)

select
    concat_ws('|', hs_code, cast(supplier_key as string)) as alternative_supplier_key,
    ref_year,
    supplier_ref_year,
    hs_code as hs4_code,
    product_name,
    product_sector,
    supplier_key,
    supplier_name,
    top_supplier_name,
    top_supplier_share_pct,
    top_supplier_imports_usd,
    world_exports_usd,
    india_imports_usd,
    (india_imports_usd > 0) as already_supplies_india,
    spare_exports_usd,
    100.0 * spare_exports_usd / top_supplier_imports_usd as covers_top_supplier_pct,
    row_number() over (
        partition by hs_code order by spare_exports_usd desc, supplier_key
    ) as alternative_rank,
    -- Hong Kong, Singapore, the Netherlands and the UAE re-export large volumes made elsewhere;
    -- the UAE produces its own energy
    (supplier_key in (344, 702, 528) or (supplier_key = 784 and product_sector != 'Energy')) as is_reexport_hub,
    -- China and Hong Kong are not independent alternatives to each other
    (top_supplier_key in (156, 344) and supplier_key in (156, 344)) as linked_to_top_supplier
from candidates
