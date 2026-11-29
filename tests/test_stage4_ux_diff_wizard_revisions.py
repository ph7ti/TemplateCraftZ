"""Stage 4 tests: Version diff (6.0 <-> 7.0), Guided Wizard generator and Revision Rollback."""

import json

import pytest

from core.adapters import compare_versions_export, export_yaml
from core.catalog import generate_wizard_template
from core.linter import lint_template
from studio.models import AuditLogEntry


def test_version_diff_highlights_60_vs_70_differences():
    tpl = {
        "name": "Diff Demo",
        "version": "7.0",
        "groups": ["Templates/Custom"],
        "items": [
            {"name": "CPU util", "key_": "system.cpu.util", "value_type": "float", "timeout": "15s"},
        ],
        "triggers": [
            {"name": "CPU alta", "expression": "min(/TEMPLATE/system.cpu.util,30m)>90", "priority": "high"},
        ],
    }
    diff = compare_versions_export(tpl, from_version="6.0", to_version="7.0", fmt="yaml")
    assert diff["added_lines"] > 0
    assert diff["removed_lines"] > 0
    assert any("template_groups" in h for h in diff["highlights"])
    assert any("Timeout" in h for h in diff["highlights"])
    assert "-  groups:" in diff["unified_diff"]
    assert "+  template_groups:" in diff["unified_diff"]


@pytest.mark.parametrize(
    "asset,profile,modules",
    [
        ("linux", "heavy_batch", ["cpu", "disk_io", "reboot", "filesystems_lld", "ping"]),
        ("windows", "balanced", ["cpu", "disk_io", "reboot", "filesystems_lld", "windows_services_lld"]),
        ("http_api", "critical_realtime", ["tls"]),
        ("snmp_device", "balanced", ["snmp_interfaces_lld", "ping"]),
        ("custom", "heavy_batch", []),
    ],
)
def test_wizard_generates_valid_exportable_templates(asset, profile, modules):
    tpl = generate_wizard_template(
        {
            "asset": asset,
            "workload_profile": profile,
            "modules": modules,
            "version": "7.0",
        }
    )
    lint = lint_template(tpl)
    assert lint["ok"] is True
    assert "zabbix_export:" in export_yaml(tpl, target_version="7.0")
    assert "zabbix_export:" in export_yaml(tpl, target_version="6.0")
    if profile == "heavy_batch":
        assert any("time()<010000" in t["expression"] for t in tpl["triggers"])
        assert any(m["value"] == "2h" for m in tpl["macros"] if "DURATION" in m["macro"])


@pytest.mark.django_db
def test_stage4_api_wizard_diff_and_revision_rollback(client):
    # 1. Wizard endpoint
    wiz_res = client.post(
        "/api/v1/wizard/generate",
        data=json.dumps(
            {
                "asset": "linux",
                "workload_profile": "heavy_batch",
                "modules": ["cpu", "disk_io", "filesystems_lld"],
                "name": "ERP Batch Linux",
                "version": "7.0",
            }
        ),
        content_type="application/json",
    )
    assert wiz_res.status_code == 200
    tpl = wiz_res.json()["template"]
    assert tpl["name"] == "ERP Batch Linux"

    # 2. Save rev 1, then update to rev 2, then rollback to rev 1 (creates rev 3)
    c_res = client.post("/api/v1/templates", data=json.dumps(tpl), content_type="application/json")
    assert c_res.status_code == 201
    created = c_res.json()["template"]
    tid = created["id"]
    orig_desc = created["description"]

    created["description"] = "Descrição alterada na rev 2"
    u_res = client.put(f"/api/v1/templates/{tid}", data=json.dumps(created), content_type="application/json")
    assert u_res.status_code == 200
    assert u_res.json()["template"]["revision"] == 2

    # Inspect rev 1
    r1_res = client.get(f"/api/v1/templates/{tid}/revisions/1")
    assert r1_res.status_code == 200
    assert r1_res.json()["revision"]["payload"]["description"] == orig_desc

    # Restore rev 1 -> creates rev 3 with original description
    rest_res = client.post(f"/api/v1/templates/{tid}/revisions/1/restore")
    assert rest_res.status_code == 200
    restored = rest_res.json()["template"]
    assert restored["revision"] == 3
    assert restored["description"] == orig_desc
    assert AuditLogEntry.objects.filter(action="template.restore", target_id=tid).exists()

    # 3. Export diff endpoint
    diff_res = client.post(
        "/api/v1/export/diff",
        data=json.dumps({"template": restored, "from_version": "6.0", "to_version": "7.0", "format": "yaml"}),
        content_type="application/json",
    )
    assert diff_res.status_code == 200
    assert diff_res.json()["from_version"] == "6.0"
    assert diff_res.json()["to_version"] == "7.0"
    assert diff_res.json()["added_lines"] > 0
