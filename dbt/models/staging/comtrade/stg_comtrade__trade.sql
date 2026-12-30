with source as (
    select *
    from {{ source('bronze', 'comtrade') }}
),

staged as (
    select
        cast(typeCode as string) as type_code,
        cast(freqCode as string) as freq_code,
        cast(refPeriodId as integer) as ref_period_id,
        cast(refYear as integer) as ref_year,
        cast(refMonth as integer) as ref_month,
        cast(period as string) as reporting_period,
        make_date(
            cast(left(cast(period as string), 4) as integer),
            cast(right(cast(period as string), 2) as integer),
            1
        ) as reporting_month,
        cast(reporterCode as integer) as reporter_code,
        cast(reporterISO as string) as reporter_iso,
        cast(reporterDesc as string) as reporter_desc,
        cast(flowCode as string) as flow_code,
        cast(flowDesc as string) as flow_desc,
        cast(partnerCode as integer) as partner_code,
        cast(partnerISO as string) as partner_iso,
        cast(partnerDesc as string) as partner_desc,
        coalesce(cast(partner2Code as integer), 0) as partner2_code,
        cast(partner2ISO as string) as partner2_iso,
        cast(partner2Desc as string) as partner2_desc,
        cast(classificationCode as string) as classification_code,
        cast(classificationSearchCode as string) as classification_search_code,
        cast(isOriginalClassification as boolean) as is_original_classification,
        cast(cmdCode as string) as hs_code,
        left(cast(cmdCode as string), 2) as hs2_code,
        cast(cmdDesc as string) as cmd_desc,
        coalesce(
            cast(aggrLevel as integer),
            length(cast(cmdCode as string))
        ) as aggr_level,
        cast(isLeaf as boolean) as is_leaf,
        coalesce(cast(customsCode as string), 'C00') as customs_procedure_code,
        cast(customsDesc as string) as customs_desc,
        cast(mosCode as string) as mos_code,
        coalesce(cast(motCode as integer), 0) as transport_mode_code,
        cast(motDesc as string) as mot_desc,
        cast(qtyUnitCode as integer) as qty_unit_code,
        cast(qtyUnitAbbr as string) as qty_unit_abbr,
        cast(qty as double) as quantity,
        cast(isQtyEstimated as boolean) as is_qty_estimated,
        cast(altQtyUnitCode as integer) as alt_qty_unit_code,
        cast(altQtyUnitAbbr as string) as alt_qty_unit_abbr,
        cast(altQty as double) as alt_quantity,
        cast(isAltQtyEstimated as boolean) as is_alt_qty_estimated,
        cast(netWgt as double) as net_weight_kg,
        cast(isNetWgtEstimated as boolean) as is_net_wgt_estimated,
        cast(grossWgt as double) as gross_weight_kg,
        cast(isGrossWgtEstimated as boolean) as is_gross_wgt_estimated,
        cast(cifvalue as double) as cif_value_usd,
        cast(fobvalue as double) as fob_value_usd,
        cast(primaryValue as double) as trade_value_usd,
        cast(legacyEstimationFlag as integer) as legacy_estimation_flag,
        cast(isReported as boolean) as is_reported,
        cast(isAggregate as boolean) as is_aggregate,
        (netWgt is null and qty is null) as is_quantity_missing,
        cast(_batch_id as string) as batch_id,
        cast(_source_name as string) as source_name,
        cast(_record_hash as string) as record_hash,
        cast(_extracted_at_utc as string) as extracted_at_utc
    from source
)

select * from staged
