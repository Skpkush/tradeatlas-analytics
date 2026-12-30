-- Gold Mart: India's yearly balance with each partner, by HS2 sector.
-- Exports are FOB and imports are CIF, so the balance slightly overstates deficits.

with months as (
    select ref_year, count(distinct ref_month) as months_reported
    from {{ ref('fct_bilateral_trade') }}
    group by 1
)

select
    concat_ws('|', cast(t.ref_year as string), t.hs2_code, cast(t.partner_country_key as string)) as trade_balance_key,
    t.ref_year,
    m.months_reported,
    (m.months_reported < 12) as is_partial_year,
    t.hs2_code,
    t.industry_key,
    t.partner_country_key,
    t.partner_country_name,
    sum(case when t.trade_flow_key = 'X' then t.trade_value_usd else 0 end) as exports_fob_usd,
    sum(case when t.trade_flow_key = 'M' then t.trade_value_usd else 0 end) as imports_cif_usd,
    sum(case when t.trade_flow_key = 'X' then t.trade_value_usd else -t.trade_value_usd end)
        as balance_fob_minus_cif_usd
from {{ ref('fct_bilateral_trade') }} t
join months m on t.ref_year = m.ref_year
where t.trade_flow_key in ('X', 'M')
  and t.partner_type in ('COUNTRY', 'TAIWAN_PROXY')
group by 1, 2, 3, 4, 5, 6, 7, 8
