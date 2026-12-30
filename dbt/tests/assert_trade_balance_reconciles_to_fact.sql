-- Every dollar of ranked-partner trade in the fact must appear once in the balance mart.
with mart as (
    select sum(exports_fob_usd + imports_cif_usd) as usd from {{ ref('mart_trade_balance') }}
),

fact as (
    select sum(trade_value_usd) as usd
    from {{ ref('fct_bilateral_trade') }}
    where partner_type in ('COUNTRY', 'TAIWAN_PROXY') and trade_flow_key in ('M', 'X')
)

select mart.usd as mart_usd, fact.usd as fact_usd
from mart
cross join fact
where abs(mart.usd - fact.usd) > 1
