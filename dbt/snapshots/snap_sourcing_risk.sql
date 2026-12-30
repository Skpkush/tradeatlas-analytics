{% snapshot snap_sourcing_risk %}
{{ config(schema='snapshots', unique_key='sourcing_risk_key', strategy='check',
          check_cols=['hhi', 'total_bilateral_usd', 'months_reported']) }}
-- Keeps every published version of the yearly concentration figures, so a source revision never silently rewrites
-- history. Values are rounded so floating-point noise does not create versions.
select
    sourcing_risk_key,
    ref_year,
    trade_flow_key,
    hs2_code,
    months_reported,
    round(total_bilateral_usd, 0) as total_bilateral_usd,
    round(hhi_as_reported, 2) as hhi,
    top_1_partner_name
from {{ ref('mart_sourcing_risk') }}
{% endsnapshot %}
