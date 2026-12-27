-- Silver unified country & partner area reference with explicit partner_type:
-- COUNTRY, WORLD, SPECIAL_OR_NES, SELF (for India 699; also checked dynamically against reporter_code in Gold).

with reporters as (
    select
        comtrade_code,
        country_name,
        iso3_code,
        iso2_code,
        effective_from,
        effective_to,
        batch_id,
        extracted_at_utc,
        row_number() over (partition by comtrade_code order by extracted_at_utc desc) as rn
    from {{ ref('stg_ref__comtrade_reporters') }}
),

partners as (
    select
        comtrade_code,
        partner_name,
        iso3_code,
        iso2_code,
        is_group,
        effective_from,
        effective_to,
        batch_id,
        extracted_at_utc,
        row_number() over (partition by comtrade_code order by extracted_at_utc desc) as rn
    from {{ ref('stg_ref__comtrade_partners') }}
),

rep_cur as (select * from reporters where rn = 1),
prt_cur as (select * from partners where rn = 1),

unified as (
    select
        coalesce(r.comtrade_code, p.comtrade_code) as comtrade_code,
        coalesce(r.country_name, p.partner_name) as country_name,
        coalesce(r.iso3_code, p.iso3_code) as iso3_code,
        coalesce(r.iso2_code, p.iso2_code) as iso2_code,
        (r.comtrade_code is not null) as is_reporter,
        (p.comtrade_code is not null) as is_partner,
        coalesce(p.is_group, false) as is_group,
        (coalesce(r.comtrade_code, p.comtrade_code) = 0) as is_world_aggregate,
        coalesce(r.effective_from, p.effective_from) as effective_from,
        coalesce(r.effective_to, p.effective_to) as effective_to,
        coalesce(r.batch_id, p.batch_id) as batch_id,
        coalesce(r.extracted_at_utc, p.extracted_at_utc) as extracted_at_utc
    from rep_cur r
    full outer join prt_cur p
        on r.comtrade_code = p.comtrade_code
)

select
    comtrade_code,
    case
        when comtrade_code = 490 then 'Taiwan (reported as Other Asia, nes)'
        else country_name
    end as country_name,
    country_name as source_country_name,
    iso3_code,
    iso2_code,
    is_reporter,
    is_partner,
    is_group,
    is_world_aggregate,
    effective_from,
    effective_to,
    batch_id,
    extracted_at_utc,
    case
        when comtrade_code = 0 then 'WORLD'
        when comtrade_code = 699 then 'SELF'
        when comtrade_code = 490 then 'TAIWAN_PROXY'
        when is_group = true
          or iso2_code is null
          or iso3_code is null
          or iso3_code in ('_X', 'S19', 'XX', 'X1', 'X2')
          or lower(country_name) like '%, nes%'
          or lower(country_name) like '%bunkers%'
          or lower(country_name) like '%free zones%'
          or lower(country_name) like '%special categories%'
          or lower(country_name) like '%unspecified%'
            then 'SPECIAL_OR_NES'
        else 'COUNTRY'
    end as partner_type
from unified
