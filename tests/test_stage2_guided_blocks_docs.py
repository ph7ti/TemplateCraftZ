"""Tests for Stage 2: Trigger Builder compiler/inferrer, Quick Fixes, Block Catalog & Docs Catalog."""

import json

import pytest

from core.catalog import get_base_templates, get_block_catalog, get_doc_topic, get_docs_catalog, get_recipes
from core.linter import apply_quick_fix, lint_template
from core.trigger_builder import compile_guided_trigger, infer_guided_meta
from core.validator import extract_expression_item_refs


def test_compile_guided_trigger_sustained_with_hysteresis_and_backup_window():
    compiled = compile_guided_trigger(
        {
            "item_key": "system.cpu.util",
            "item_name": "Uso de CPU",
            "mode": "sustained_above",
            "threshold": "{$CPU.UTIL.CRIT}",
            "duration": "{$CPU.UTIL.DURATION}",
            "hysteresis_enabled": True,
            "recovery_threshold": "{$CPU.UTIL.RECOVERY}",
            "recovery_duration": "10m",
            "exclude_window_enabled": True,
            "exclude_start": "01:00",
            "exclude_end": "05:00",
        }
    )
    assert compiled["expression"] == "min(/TEMPLATE/system.cpu.util,{$CPU.UTIL.DURATION})>{$CPU.UTIL.CRIT} and (time()<010000 or time()>=050000)"
    assert compiled["recovery_mode"] == "recovery_expression"
    assert compiled["recovery_expression"] == "max(/TEMPLATE/system.cpu.util,10m)<{$CPU.UTIL.RECOVERY}"
    assert "01:00–05:00" in compiled["human_summary"]

    # Round-trip inference back to guided meta
    inferred = infer_guided_meta(compiled)
    assert inferred is not None
    assert inferred["item_key"] == "system.cpu.util"
    assert inferred["mode"] == "sustained_above"
    assert inferred["hysteresis_enabled"] is True
    assert inferred["exclude_window_enabled"] is True
    assert inferred["exclude_start"] == "01:00"
    assert inferred["exclude_end"] == "05:00"


def test_compile_guided_trigger_overnight_window_and_event_log():
    overnight = compile_guided_trigger(
        {
            "item_key": "system.cpu.util[,iowait]",
            "mode": "percentile95_above",
            "threshold": "40",
            "duration": "1h",
            "exclude_window_enabled": True,
            "exclude_start": "22:00",
            "exclude_end": "04:00",
        }
    )
    assert "percentile(/TEMPLATE/system.cpu.util[,iowait],1h,95)>40" in overnight["expression"]
    assert "(time()>=040000 and time()<220000)" in overnight["expression"]

    ev = compile_guided_trigger(
        {
            "item_key": 'eventlog[System,,"Error|Critical",,^(6008|41)$,,skip]',
            "mode": "event_detected",
            "duration": "30m",
        }
    )
    assert ev["expression"] == 'nodata(/TEMPLATE/eventlog[System,,"Error|Critical",,^(6008|41)$,,skip],30m)=0'
    assert ev["manual_close"] is True


def test_linter_quick_fixes_raise_score_cleanly():
    noisy = {
        "name": "Noisy CPU",
        "version": "7.0",
        "items": [{"name": "CPU util", "key_": "system.cpu.util", "value_type": "float", "units": "%", "description": "CPU"}],
        "triggers": [
            {
                "id": "1" * 32,
                "name": "CPU alta",
                "expression": "last(/TEMPLATE/system.cpu.util)>85",
                "priority": "high",
            }
        ],
    }
    report1 = lint_template(noisy)
    codes1 = {f["code"] for f in report1["findings"]}
    assert "volatile_last_function" in codes1
    assert "missing_hysteresis" in codes1
    tid = report1["findings"][0]["entity_id"]

    # Apply quick fix 1: last() -> min(..., {$CPU.UTIL.DURATION})
    tpl = apply_quick_fix(noisy, fix_code="volatile_last_function", entity_id=tid)
    assert "min(/TEMPLATE/system.cpu.util,{$CPU.UTIL.DURATION})>85" in tpl["triggers"][0]["expression"]
    assert any(m["macro"] == "{$CPU.UTIL.DURATION}" for m in tpl["macros"])

    # Apply quick fix 2: add hysteresis
    tpl = apply_quick_fix(tpl, fix_code="missing_hysteresis", entity_id=tid)
    assert tpl["triggers"][0]["recovery_mode"] == "recovery_expression"
    assert "<70" in tpl["triggers"][0]["recovery_expression"]

    report2 = lint_template(tpl)
    assert report2["score"] > report1["score"]


def test_docs_catalog_adapts_official_urls_per_version():
    for ver in ("6.0", "6.4", "7.0"):
        topic = get_doc_topic("hysteresis", version=ver)
        assert topic is not None
        assert f"https://www.zabbix.com/documentation/{ver}/en/manual/" in topic["url"]
    assert len(get_docs_catalog("7.0", category="anti-fadiga")) >= 4


def test_block_catalog_has_typed_resources_and_conditions():
    cat = get_block_catalog()
    res_ids = {r["id"] for r in cat["resources"]}
    assert {"linux", "windows", "http_api", "snmp_device", "custom_script"} <= res_ids
    win = next(r for r in cat["resources"] if r["id"] == "windows")
    assert any("6008" in m["key_"] for m in win["metrics"])
    assert any("1074" in m["key_"] for m in win["metrics"])


@pytest.mark.django_db
def test_stage2_django_api_endpoints(client):
    docs_res = client.get("/api/v1/docs?version=6.0")
    assert docs_res.status_code == 200
    assert docs_res.json()["version"] == "6.0"
    assert all("/6.0/" in t["url"] for t in docs_res.json()["topics"])

    blocks_res = client.get("/api/v1/blocks/catalog")
    assert blocks_res.status_code == 200
    assert len(blocks_res.json()["resources"]) >= 5

    comp_res = client.post(
        "/api/v1/triggers/compile",
        data=json.dumps({"item_key": "system.cpu.util", "mode": "sustained_above", "threshold": "90", "duration": "30m", "hysteresis_enabled": True, "recovery_threshold": "75"}),
        content_type="application/json",
    )
    assert comp_res.status_code == 200
    assert comp_res.json()["recovery_mode"] == "recovery_expression"

    # Quick fix endpoint
    tpl = {
        "name": "QuickFix API Test",
        "version": "7.0",
        "items": [{"name": "CPU", "key_": "system.cpu.util", "value_type": "float", "description": "CPU"}],
        "triggers": [{"id": "a" * 32, "name": "CPU 5m", "expression": "min(/TEMPLATE/system.cpu.util,5m)>90", "priority": "high"}],
    }
    qf_res = client.post(
        "/api/v1/lint/quick-fix",
        data=json.dumps({"template": tpl, "code": "short_sustained_window", "entity_id": "a" * 32}),
        content_type="application/json",
    )
    assert qf_res.status_code == 200
    fixed = qf_res.json()["template"]
    assert "{$CPU.UTIL.DURATION}" in fixed["triggers"][0]["expression"]


def test_every_base_template_and_recipe_trigger_binds_to_existing_metric():
    """Guarantees zero orphaned triggers and exact infer_guided_meta binding (including /, commas, perf_counter, eventlog)."""
    for source in get_base_templates() + get_recipes():
        item_keys = {i["key_"] for i in source["items"]}
        for trig in source["triggers"]:
            refs = extract_expression_item_refs(trig["expression"])
            assert refs, f"Trigger '{trig['name']}' in '{source['id']}' has no item reference"
            for _, key in refs:
                assert key in item_keys, f"Trigger '{trig['name']}' in '{source['id']}' references missing key '{key}'"
            inferred = infer_guided_meta(trig)
            assert inferred is not None, f"Failed to infer guided meta for '{trig['name']}'"
            assert inferred["item_key"] in item_keys, f"Inferred item_key '{inferred['item_key']}' not in items of '{source['id']}'"

