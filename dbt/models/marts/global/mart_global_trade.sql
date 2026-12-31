-- Gold Mart: every reporting country's annual trade with the world, in total and for the three HS2 sectors.
-- "World" is the sum of countries that reported that year, so shares shift when a large country has not reported yet.

with totals as (
    select
        a.ref_year,
        a.hs_code,
        a.reporter_code as country_key,
        c.country_name,
        c.iso3_code,
        sum(case when a.flow_code = 'X' then a.trade_value_usd end) as exports_fob_usd,
        sum(case when a.flow_code = 'M' then a.trade_value_usd end) as imports_cif_usd
    from {{ ref('trade_annual') }} a
    join {{ ref('dim_country') }} c on a.reporter_code = c.country_key
    where a.dataset in ('global_exports', 'global_imports')
      and a.partner_code = 0
      and c.partner_type != 'SPECIAL_OR_NES'
    group by 1, 2, 3, 4, 5
)

select
    concat_ws('|', cast(ref_year as string), hs_code, cast(country_key as string)) as global_trade_key,
    ref_year,
    hs_code,
    case hs_code
        when 'TOTAL' then 'All goods'
        when '27' then 'Energy'
        when '30' then 'Pharmaceuticals'
        when '85' then 'Electronics'
    end as sector_name,
    country_key,
    country_name,
    iso3_code,
    exports_fob_usd,
    imports_cif_usd,
    exports_fob_usd - imports_cif_usd as balance_fob_minus_cif_usd,
    100.0 * exports_fob_usd / sum(exports_fob_usd) over (partition by ref_year, hs_code) as export_share_pct,
    cast(case when exports_fob_usd is not null then rank() over (
        partition by ref_year, hs_code order by coalesce(exports_fob_usd, 0) desc
    ) end as bigint) as export_rank,
    count(exports_fob_usd) over (partition by ref_year, hs_code) as countries_reporting_exports
from totals
