"""Validation tests for the Phase 7 Power BI PBIP, TMDL SemanticModel, and 7-page PBIR Report."""

from __future__ import annotations

import json
import re
from pathlib import Path

from powerbi.configure_data_folder import configure_data_folder
from powerbi.deploy_to_fabric import model_parts

PBI_ROOT = Path("powerbi")


def test_pbip_and_pbir_json_files_are_valid() -> None:
    pbip = json.loads((PBI_ROOT / "TradeAtlas.pbip").read_text(encoding="utf-8"))
    assert pbip["artifacts"][0]["report"]["path"] == "TradeAtlas.Report"

    pbism = json.loads(
        (PBI_ROOT / "TradeAtlas.SemanticModel" / "definition.pbism").read_text(encoding="utf-8")
    )
    assert pbism["version"] == "4.2"

    pbir = json.loads(
        (PBI_ROOT / "TradeAtlas.Report" / "definition.pbir").read_text(encoding="utf-8")
    )
    assert pbir["datasetReference"]["byPath"]["path"] == "../TradeAtlas.SemanticModel"

    report_def = PBI_ROOT / "TradeAtlas.Report" / "definition"
    assert json.loads((report_def / "version.json").read_text(encoding="utf-8"))["version"] == "2.0.0"
    report_json = json.loads((report_def / "report.json").read_text(encoding="utf-8"))
    assert "themeCollection" in report_json

    pages_meta = json.loads((report_def / "pages" / "pages.json").read_text(encoding="utf-8"))
    assert len(pages_meta["pageOrder"]) == 7
    total_visuals = 0
    for pid in pages_meta["pageOrder"]:
        page_dir = report_def / "pages" / pid
        page_json = json.loads((page_dir / "page.json").read_text(encoding="utf-8"))
        assert page_json["name"] == pid
        visual_files = list((page_dir / "visuals").glob("*/visual.json"))
        assert len(visual_files) >= 2, f"Page {pid} has too few visuals"
        for vf in visual_files:
            vj = json.loads(vf.read_text(encoding="utf-8"))
            assert "visual" in vj and "visualType" in vj["visual"]
            total_visuals += 1
    assert total_visuals >= 30


def test_tmdl_model_tables_and_all_dax_measures_exist() -> None:
    sm_def = PBI_ROOT / "TradeAtlas.SemanticModel" / "definition"
    assert (sm_def / "database.tmdl").exists()
    assert (sm_def / "relationships.tmdl").exists()

    model_text = (sm_def / "model.tmdl").read_text(encoding="utf-8")
    referenced_tables = re.findall(r"^ref table '?(.+?)'?$", model_text, flags=re.MULTILINE)
    # Power BI Desktop adds hidden auto date tables; only the authored tables are counted
    authored = [t for t in referenced_tables if not t.startswith(("LocalDateTable_", "DateTableTemplate_"))]
    assert len(authored) == 19
    for tbl in referenced_tables:
        assert (sm_def / "tables" / f"{tbl}.tmdl").exists(), f"Missing TMDL file for {tbl}"

    measures_text = (sm_def / "tables" / "_Measures.tmdl").read_text(encoding="utf-8")
    required_measures = [
        "Total Imports",
        "Total Exports",
        "Trade Balance",
        "Import YoY %",
        "Export YoY %",
        "Import MoM %",
        "Country Share %",
        "Product Share %",
        "Top 3 Partner Share",
        "HHI",
        "HHI (China + HK Combined)",
        "Active Partner Count",
        "Ranked Partners",
        "Benchmark Price",
        "Commodity Price Change",
        "Rolling Volatility",
        "Trade Unit Value",
        "Last Reported Month",
        "Trade Coverage %",
        "Revision Count",
        "Test Pass Rate",
        "Pipeline Success Rate",
        "Dataset Freshness",
    ]
    for m in required_measures:
        # TMDL only quotes names that need it, so Desktop writes `measure HHI`
        assert re.search(rf"^\s*measure '?{re.escape(m)}'? =", measures_text, re.MULTILINE), f"Missing: {m}"


def test_operations_measures_are_not_hardcoded() -> None:
    text = (PBI_ROOT / "TradeAtlas.SemanticModel/definition/tables/_Measures.tmdl").read_text(encoding="utf-8")
    for m in ("Trade Coverage %", "Test Pass Rate", "Pipeline Success Rate"):
        assert re.search(rf"measure '{re.escape(m)}' = DIVIDE\(SUM\(ops_status\[", text), m


def _visuals() -> dict[str, dict]:
    pages = PBI_ROOT / "TradeAtlas.Report" / "definition" / "pages"
    return {p.parent.name: json.loads(p.read_text(encoding="utf-8")) for p in pages.glob("*/visuals/*/visual.json")}


def test_hormuz_chart_does_not_add_overlapping_windows() -> None:
    filters = json.dumps(_visuals()["p4_hormuz_lmdi"]["filterConfig"])
    assert "window_type" in filters
    assert "MAR_AUG_MAIN" in filters
    assert "JAN_AUG" not in filters


def test_sector_and_benchmark_slicers_start_on_one_value() -> None:
    visuals = _visuals()
    for name, default in (("p3_slicer_sector", "Electronics"), ("p4_slicer_benchmark", "Crude oil, Brent"), ("p7_slicer_product", "Integrated circuits (chips)"), ("p7_slicer_cut", "30L")):
        assert visuals[name]["visual"]["visualType"] == "slicer"
        assert default in json.dumps(visuals[name]["visual"]["objects"]["general"])


def test_configure_data_folder_rewrites_only_the_path(tmp_path: Path) -> None:
    expressions = tmp_path / "expressions.tmdl"
    expressions.write_bytes(b'expression DataFolder = "C:\\old\\data" meta [IsParameterQuery=true]\r\n')
    target = tmp_path / "new" / "data"
    assert configure_data_folder(expressions, target) is True
    assert expressions.read_bytes().decode() == f'expression DataFolder = "{target}" meta [IsParameterQuery=true]\r\n'
    assert configure_data_folder(expressions, target) is False


def test_fabric_model_reads_one_onelake_folder_and_no_local_path() -> None:
    parts = model_parts("https://onelake.example/ws/lh/Files/powerbi")
    text = b"".join(parts.values()).decode()
    assert "definition.pbism" in parts
    assert text.count("AzureStorage.DataLake(DataFolder)") == 17
    assert "File.Contents" not in text
    assert 'expression DataFolder = "https://onelake.example/ws/lh/Files/powerbi"' in text


def test_report_theme_is_registered_and_published() -> None:
    from powerbi.deploy_to_fabric import report_parts

    report = json.loads((PBI_ROOT / "TradeAtlas.Report/definition/report.json").read_text(encoding="utf-8"))
    theme = report["themeCollection"]["customTheme"]["name"]
    assert any(i["name"] == theme for p in report["resourcePackages"] for i in p["items"])
    assert f"StaticResources/RegisteredResources/{theme}" in report_parts("model-id")


def test_every_page_has_a_title_band_and_page_buttons_and_nothing_overlaps() -> None:
    for page_dir in (PBI_ROOT / "TradeAtlas.Report/definition/pages").glob("page*_*"):
        page = json.loads((page_dir / "page.json").read_text(encoding="utf-8"))
        visuals = [json.loads(f.read_text(encoding="utf-8")) for f in page_dir.glob("visuals/*/visual.json")]
        assert {"textbox", "pageNavigator"} <= {v["visual"]["visualType"] for v in visuals}
        boxes = [v["position"] for v in visuals]
        for i, a in enumerate(boxes):
            assert a["x"] + a["width"] <= page["width"] and a["y"] + a["height"] <= page["height"]
            for b in boxes[i + 1 :]:
                apart_x = a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
                apart_y = a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"]
                assert apart_x or apart_y, (page_dir.name, a, b)


def test_every_page_explains_itself_and_has_enough_charts() -> None:
    plain = {"textbox", "pageNavigator", "card", "slicer"}
    for page_dir in (PBI_ROOT / "TradeAtlas.Report/definition/pages").glob("page*_*"):
        visuals = {f.parent.name: json.loads(f.read_text(encoding="utf-8")) for f in page_dir.glob("visuals/*/visual.json")}
        page = page_dir.name.split("_")[0]
        assert "How to read this page" in json.dumps(visuals[f"{page}_guide"])
        assert visuals[f"{page}_insight"]["visual"]["visualType"] == "card"
        assert sum(v["visual"]["visualType"] not in plain for v in visuals.values()) >= 4, page


def test_every_measure_and_column_used_in_the_report_exists() -> None:
    tables = PBI_ROOT / "TradeAtlas.SemanticModel/definition/tables"
    known = {
        f.stem: set(re.findall(r"^\t(?:measure|column) '?(.+?)'?(?: =.*)?$", f.read_text(encoding="utf-8"), re.MULTILINE))
        for f in tables.glob("*.tmdl")
    }

    def check(node: object, name: str) -> None:
        if isinstance(node, dict):
            for kind in ("Measure", "Column"):
                field = node.get(kind)
                entity = field.get("Expression", {}).get("SourceRef", {}).get("Entity") if isinstance(field, dict) else None
                if entity:
                    assert field["Property"] in known[entity], (name, entity, field["Property"])
            for child in node.values():
                check(child, name)
        elif isinstance(node, list):
            for child in node:
                check(child, name)

    for name, visual in _visuals().items():
        check(visual, name)
