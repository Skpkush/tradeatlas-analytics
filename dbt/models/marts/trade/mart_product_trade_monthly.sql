-- Gold Mart: India's monthly trade by product (HS4). Imports are CIF and exports FOB, so never add them together.
-- Only months where every product was downloaded are published: a month is complete when its products add up to
-- the chapter total that UN Comtrade reports.

with partner_rows as (
    select
        t.*,
        c.country_name,
        c.partner_type in ('COUNTRY', 'TAIWAN_PROXY') and t.partner_code != t.reporter_code as is_ranked_partner
    from {{ ref('trade_products_hs4') }} t
    join {{ ref('dim_country') }} c on t.partner_code = c.country_key
    where not t.is_world_total
      and t.reporter_code = 699
),

chapter_products as (
    select reporting_period, flow_code, hs2_code, sum(trade_value_usd) as products_usd
    from partner_rows
    group by 1, 2, 3
),

chapter_totals as (
    select reporting_period, flow_code, hs2_code, sum(trade_value_usd) as chapter_usd
    from {{ ref('trade_monthly') }}
    where reporter_code = 699
    group by 1, 2, 3
),

complete_months as (
    select p.reporting_period, p.flow_code
    from chapter_products p
    join chapter_totals c
        on p.reporting_period = c.reporting_period and p.flow_code = c.flow_code and p.hs2_code = c.hs2_code
    group by 1, 2
    having count(*) = 3 and max(abs(p.products_usd - c.chapter_usd) / c.chapter_usd) < 0.005
),

ranked as (
    select
        p.*,
        case when is_ranked_partner then
            100.0 * trade_value_usd / nullif(
                sum(case when is_ranked_partner then trade_value_usd end)
                    over (partition by p.reporting_period, p.flow_code, hs4_code), 0)
        end as share_pct,
        row_number() over (
            partition by p.reporting_period, p.flow_code, hs4_code
            order by is_ranked_partner desc, trade_value_usd desc, partner_code
        ) as partner_rank
    from partner_rows p
    join complete_months m on p.reporting_period = m.reporting_period and p.flow_code = m.flow_code
),

monthly as (
    select
        reporting_month,
        ref_year,
        flow_code,
        hs4_code,
        hs2_code,
        sum(trade_value_usd) as trade_value_usd,
        sum(net_weight_kg) as net_weight_kg,
        count(distinct case when is_ranked_partner and trade_value_usd > 0 then partner_code end) as partner_count,
        max(case when partner_rank = 1 and is_ranked_partner then country_name end) as top_partner_name,
        max(case when partner_rank = 1 then share_pct end) as top_partner_share_pct,
        sum(share_pct * share_pct) as hhi
    from ranked
    group by 1, 2, 3, 4, 5
)

select
    concat_ws('|', cast(m.reporting_month as string), m.flow_code, m.hs4_code) as product_month_key,
    m.reporting_month,
    m.ref_year,
    m.flow_code,
    m.hs4_code,
    n.short_name as product_name,
    i.industry_name as sector_name,
    m.trade_value_usd,
    m.net_weight_kg,
    m.partner_count,
    m.top_partner_name,
    m.top_partner_share_pct,
    m.hhi
from monthly m
join {{ ref('product_hs4_names') }} n on m.hs4_code = cast(n.hs4_code as string)
join {{ ref('dim_industry_hs_map') }} i on m.hs2_code = cast(i.hs2_code as string)
