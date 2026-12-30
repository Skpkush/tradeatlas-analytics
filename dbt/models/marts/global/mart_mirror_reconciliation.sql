-- Gold Mart: what India says it imported against what the partner says it exported to India.
-- India's figure (CIF) includes freight and insurance, the partner's (FOB) does not, so India's is normally higher.

with india as (
    select ref_year, hs_code, partner_code, trade_value_usd as india_reported_cif_usd
    from {{ ref('trade_annual') }}
    where dataset = 'india_imports' and partner_code != 0 and trade_value_usd > 0
),

partner as (
    select ref_year, hs_code, reporter_code as partner_code, trade_value_usd as partner_reported_fob_usd
    from {{ ref('trade_annual') }}
    where dataset = 'mirror_exports' and partner_code = 699 and trade_value_usd > 0
),

reporting as (
    select distinct ref_year, reporter_code
    from {{ ref('trade_annual') }}
    where dataset = 'global_exports'
),

paired as (
    select
        coalesce(i.ref_year, p.ref_year) as ref_year,
        coalesce(i.hs_code, p.hs_code) as hs_code,
        coalesce(i.partner_code, p.partner_code) as partner_code,
        i.india_reported_cif_usd,
        p.partner_reported_fob_usd
    from india i
    full outer join partner p
        on i.ref_year = p.ref_year and i.hs_code = p.hs_code and i.partner_code = p.partner_code
)

select
    concat_ws('|', cast(x.ref_year as string), x.hs_code, cast(x.partner_code as string)) as mirror_key,
    x.ref_year,
    x.hs_code as hs4_code,
    m.product_name,
    x.partner_code as partner_key,
    c.country_name as partner_name,
    x.india_reported_cif_usd,
    x.partner_reported_fob_usd,
    x.india_reported_cif_usd - x.partner_reported_fob_usd as gap_usd,
    x.india_reported_cif_usd / x.partner_reported_fob_usd as cif_fob_ratio,
    case
        when r.reporter_code is null then 'PARTNER_NOT_REPORTED_YET'
        when x.partner_reported_fob_usd is null then 'ONLY_INDIA_REPORTS'
        when x.india_reported_cif_usd is null then 'ONLY_PARTNER_REPORTS'
        when x.india_reported_cif_usd / x.partner_reported_fob_usd > 1.25 then 'INDIA_HIGHER'
        when x.india_reported_cif_usd / x.partner_reported_fob_usd < 0.9 then 'PARTNER_HIGHER'
        else 'CLOSE'
    end as reconciliation_status
from paired x
join {{ ref('product_hs4_map') }} m on x.hs_code = cast(m.hs4_code as string)
join {{ ref('dim_country') }} c on x.partner_code = c.country_key
left join reporting r on x.ref_year = r.ref_year and x.partner_code = r.reporter_code
where c.partner_type in ('COUNTRY', 'TAIWAN_PROXY')
