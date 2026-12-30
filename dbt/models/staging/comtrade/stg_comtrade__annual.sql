-- Annual UN Comtrade extracts; `dataset` says which side of the trade was fixed (see ingestion/connectors/comtrade_annual.py)
select
    cast(dataset as string) as dataset,
    cast(refYear as integer) as ref_year,
    cast(reporterCode as integer) as reporter_code,
    cast(partnerCode as integer) as partner_code,
    cast(flowCode as string) as flow_code,
    cast(cmdCode as string) as hs_code,
    cast(classificationCode as string) as classification_code,
    cast(primaryValue as double) as trade_value_usd,
    cast(netWgt as double) as net_weight_kg,
    cast(_batch_id as string) as batch_id,
    cast(_record_hash as string) as record_hash,
    cast(_extracted_at_utc as string) as extracted_at_utc
from {{ source('bronze', 'comtrade_annual') }}
