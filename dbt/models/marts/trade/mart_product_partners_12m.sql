-- Gold Mart: the ten largest partners for each product over the newest 12 complete months,
-- compared with the 12 months before. Missing months make a window incomplete, so both windows must be full.

with months as (
    select flow_code, reporting_month, row_number() over (partition by flow_code order by reporting_month desc) as month_rank
    from (select distinct flow_code, reporting_month from {{ ref('mart_product_trade_monthly') }}) d
),

windows as (
    select
        flow_code,
        reporting_month,
        case when month_rank <= 12 then 'LATEST' else 'PREVIOUS' end as period_window,
        max(reporting_month) over (partition by flow_code) as window_end_month,
        min(reporting_month) over (partition by flow_code) as oldest_month
    from months
    where month_rank <= 24
),

-- 24 months in a row have exactly 23 month steps between the first and the last
full_windows as (
    select * from windows
    where (extract(year from window_end_month) * 12 + extract(month from window_end_month))
        - (extract(year from oldest_month) * 12 + extract(month from oldest_month)) = 23
),

partners as (
    select
        t.flow_code,
        t.hs4_code,
        t.partner_code,
        w.window_end_month,
        sum(case when w.period_window = 'LATEST' then t.trade_value_usd else 0 end) as latest_usd,
        sum(case when w.period_window = 'PREVIOUS' then t.trade_value_usd else 0 end) as previous_usd
    from {{ ref('trade_products_hs4') }} t
    join full_windows w on t.flow_code = w.flow_code and t.reporting_month = w.reporting_month
    where not t.is_world_total
      and t.reporter_code = 699
      and t.partner_code != t.reporter_code
    group by 1, 2, 3, 4
),

ranked as (
    select
        p.*,
        c.country_name,
        100.0 * p.latest_usd / nullif(sum(p.latest_usd) over (partition by p.flow_code, p.hs4_code), 0) as latest_share_pct,
        100.0 * p.previous_usd / nullif(sum(p.previous_usd) over (partition by p.flow_code, p.hs4_code), 0) as previous_share_pct,
        row_number() over (partition by p.flow_code, p.hs4_code order by p.latest_usd desc, p.partner_code) as partner_rank
    from partners p
    join {{ ref('dim_country') }} c on p.partner_code = c.country_key
    where c.partner_type in ('COUNTRY', 'TAIWAN_PROXY')
)

select
    concat_ws('|', r.flow_code, r.hs4_code, cast(r.partner_code as string)) as product_partner_key,
    r.flow_code,
    r.hs4_code,
    n.short_name as product_name,
    r.window_end_month,
    r.partner_rank,
    r.country_name as partner_name,
    r.latest_usd,
    r.previous_usd,
    r.latest_share_pct,
    r.previous_share_pct
from ranked r
join {{ ref('product_hs4_names') }} n on r.hs4_code = cast(n.hs4_code as string)
where r.partner_rank <= 10
  and r.latest_usd > 0
