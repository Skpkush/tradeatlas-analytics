-- Test: Where weight coverage is sufficient, LMDI price_effect_usd + quantity_effect_usd
-- MUST sum to weight_covered_value_change_usd (within $1.00 floating-point tolerance).

select
    hormuz_impact_key,
    weight_covered_value_change_usd,
    price_effect_usd,
    quantity_effect_usd,
    abs((price_effect_usd + quantity_effect_usd) - weight_covered_value_change_usd) as residual_usd
from {{ ref('mart_hormuz_energy_impact') }}
where has_sufficient_weight_coverage = true
  and abs((price_effect_usd + quantity_effect_usd) - weight_covered_value_change_usd) > 1.0
