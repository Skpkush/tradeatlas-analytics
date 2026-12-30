-- India and the current top supplier must never appear as alternatives, and spare exports cannot exceed total exports.
select *
from {{ ref('mart_alternative_suppliers') }}
where supplier_key = 699
   or supplier_name = top_supplier_name
   or spare_exports_usd > world_exports_usd
