"""Stage 8 tests: 1-click Anti-Fatigue Hardening, Team Catalog & Promotion Quality Gate."""

from __future__ import annotations

import json
import pytest
from django.test import Client

from core.linter import apply_all_anti_fatigue_fixes
from core.promotion import evaluate_promotion_gate
from studio.models import AuditLogEntry, ZabbixEnvironmentProfile


def _noisy_linux_template():
    return {
        "name": "Template Linux Legado Barulhento",
        "template": "Template Linux Legado Barulhento",
        "version": "7.0",
        "groups": ["Templates/Operating systems"],
        "items": [
            {"name": "CPU utilization", "key_": "system.cpu.util", "type": "Zabbix agent", "value_type": "float", "interval": "1m", "units": "%"},
            {"name": "Memory utilization", "key_": "vm.memory.size[pused]", "type": "Zabbix agent", "value_type": "float", "interval": "1m", "units": "%"},
        ],
        "triggers": [
            {
                "name": "CPU alta instantânea",
                "expression": "last(/TEMPLATE/system.cpu.util)>90",
                "priority": "high",
                "recovery_mode": "expression",
                "recovery_expression": "",
                "opdata": "",
            },
            {
                "name": "Memória alta instantânea",
                "expression": "last(/TEMPLATE/vm.memory.size[pused])>85",
                "priority": "average",
                "recovery_mode": "expression",
                "recovery_expression": "",
                "opdata": "",
            },
        ],
        "macros": [],
    }


def test_harden_all_transforms_noisy_template_in_one_click():
    noisy = _noisy_linux_template()
    res = apply_all_anti_fatigue_fixes(noisy)

    assert res["before"]["score"] < 75
    assert res["applied_count"] >= 4
    assert res["after"]["counts"]["error"] == 0
    assert res["after"]["score"] >= 90
    for trig in res["template"]["triggers"]:
        assert "last(" not in trig["expression"]
        assert trig["recovery_mode"] == "recovery_expression"
        assert trig["recovery_expression"]
        assert trig["opdata"]
    assert len(res["template"]["macros"]) >= 2


def test_promotion_gate_policies_across_lab_homolog_prod():
    noisy = _noisy_linux_template()

    # Lab allows 0 errors even with warnings
    gate_lab = evaluate_promotion_gate(noisy, target_kind="lab")
    assert gate_lab["allowed"] is True

    # Homolog & Prod block noisy template
    gate_homolog_fail = evaluate_promotion_gate(noisy, target_kind="homolog", dry_run_ok=True)
    assert gate_homolog_fail["allowed"] is False

    # Harden in 1 click -> passes Homolog with dry-run, still needs RFC note for Prod
    hardened = apply_all_anti_fatigue_fixes(noisy)["template"]
    gate_homolog_ok = evaluate_promotion_gate(hardened, target_kind="homolog", dry_run_ok=True)
    assert gate_homolog_ok["allowed"] is True

    gate_prod_missing_note = evaluate_promotion_gate(hardened, target_kind="prod", dry_run_ok=True, change_note="")
    assert gate_prod_missing_note["allowed"] is False

    # Prod enforces RBAC when auth_enforced=True
    gate_prod_editor = evaluate_promotion_gate(
        hardened,
        target_kind="prod",
        dry_run_ok=True,
        change_note="RFC-2026-042 Template Linux homologado",
        actor_roles=["editor"],
        auth_enforced=True,
    )
    assert gate_prod_editor["allowed"] is False

    gate_prod_publisher = evaluate_promotion_gate(
        hardened,
        target_kind="prod",
        dry_run_ok=True,
        change_note="RFC-2026-042 Template Linux homologado",
        actor_roles=["publisher"],
        auth_enforced=True,
    )
    assert gate_prod_publisher["allowed"] is True


@pytest.mark.django_db
def test_team_catalog_filters_meta_and_one_click_clone():
    client = Client()

    # Create Linux and Windows templates
    r1 = client.post(
        "/api/v1/templates",
        data=json.dumps(_noisy_linux_template()),
        content_type="application/json",
    )
    assert r1.status_code == 201
    t_linux = r1.json()["template"]
    assert t_linux["category"] == "linux"
    assert t_linux["approval_status"] == "draft"

    r2 = client.post(
        "/api/v1/templates",
        data=json.dumps({
            "name": "Template Windows SQL Server",
            "version": "7.0",
            "groups": ["Templates/Operating systems"],
            "items": [{"name": "CPU", "key_": "perf_counter_en[cpu]", "type": "Zabbix agent", "value_type": "float"}],
            "triggers": [],
            "macros": [],
        }),
        content_type="application/json",
    )
    assert r2.status_code == 201
    t_win = r2.json()["template"]
    assert t_win["category"] == "windows"

    # Update catalog metadata (favorite, tags, approved)
    r_meta = client.patch(
        f"/api/v1/templates/{t_linux['id']}/catalog-meta",
        data=json.dumps({
            "is_favorite": True,
            "tags": "proxmox, erp, anti-fadiga",
            "approval_status": "approved",
        }),
        content_type="application/json",
    )
    assert r_meta.status_code == 200
    updated = r_meta.json()["template"]
    assert updated["is_favorite"] is True
    assert updated["approval_status"] == "approved"
    assert "proxmox" in updated["tags"]

    # Filter catalog by favorite + status + tag + include_score
    r_list = client.get("/api/v1/templates?favorite=1&status=approved&tag=proxmox&include_score=1")
    assert r_list.status_code == 200
    items = r_list.json()["templates"]
    assert len(items) == 1
    assert items[0]["id"] == t_linux["id"]
    assert "lint_score" in items[0]

    # 1-click clone creates independent UUIDs and draft status
    r_clone = client.post(
        f"/api/v1/templates/{t_linux['id']}/clone",
        data=json.dumps({"name": "Template Linux ERP Clone"}),
        content_type="application/json",
    )
    assert r_clone.status_code == 201
    cloned = r_clone.json()["template"]
    assert cloned["id"] != t_linux["id"]
    assert cloned["name"] == "Template Linux ERP Clone"
    assert cloned["approval_status"] == "draft"
    assert cloned["items"][0]["id"] != t_linux["items"][0]["id"]
    assert AuditLogEntry.objects.filter(action="template.clone", target_id=cloned["id"]).exists()


@pytest.mark.django_db
def test_stage8_harden_all_and_promote_check_and_publish_gate_endpoints():
    client = Client()
    noisy = _noisy_linux_template()

    # 1. Harden-all endpoint
    r_hard = client.post(
        "/api/v1/lint/harden-all",
        data=json.dumps({"template": noisy}),
        content_type="application/json",
    )
    assert r_hard.status_code == 200
    hard_data = r_hard.json()
    assert hard_data["after"]["score"] >= 90

    # 2. Promote-check endpoint blocks noisy template on homolog
    r_chk = client.post(
        "/api/v1/zabbix/promote-check",
        data=json.dumps({"template": noisy, "target_kind": "homolog", "dry_run_ok": True}),
        content_type="application/json",
    )
    assert r_chk.status_code == 200
    assert r_chk.json()["allowed"] is False

    # 3. Publish with enforce_quality_gate=True returns HTTP 422 before hitting Zabbix
    prof = ZabbixEnvironmentProfile.objects.create(
        name="Homolog Test Server",
        kind="homolog",
        base_url="http://192.168.0.233/zabbix",
        zabbix_version="7.0",
        allow_direct_import=True,
        require_dry_run=True,
        verify_tls=False,
    )
    r_pub = client.post(
        "/api/v1/zabbix/publish",
        data=json.dumps({
            "environment_id": prof.id,
            "token": "dummy-token-blocked-by-gate",
            "template": noisy,
            "publish_mode": "versioned",
            "confirm": True,
            "enforce_quality_gate": True,
            "dry_run_ok": True,
        }),
        content_type="application/json",
    )
    assert r_pub.status_code == 422
    assert r_pub.json()["code"] == "quality_gate_failed"
