-- Gold Dimension: dim_trade_flow (explicitly documents CIF vs FOB valuation basis)

select
    'M' as trade_flow_key,
    'M' as flow_code,
    'Import' as flow_name,
    'CIF (Cost, Insurance and Freight — typically)' as valuation_basis

union all

select
    'X' as trade_flow_key,
    'X' as flow_code,
    'Export' as flow_name,
    'FOB (Free on Board — typically)' as valuation_basis
