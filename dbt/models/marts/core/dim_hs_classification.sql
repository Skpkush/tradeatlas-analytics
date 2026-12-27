-- Gold Dimension: dim_hs_classification (version metadata for HS2017 / HS2022)

select
    'H5' as hs_classification_key,
    'H5' as classification_code,
    'HS 2017' as classification_name,
    2017 as revision_year,
    '202101' as india_observed_start_period,
    '202203' as india_observed_end_period

union all

select
    'H6' as hs_classification_key,
    'H6' as classification_code,
    'HS 2022' as classification_name,
    2022 as revision_year,
    '202204' as india_observed_start_period,
    '202608' as india_observed_end_period
