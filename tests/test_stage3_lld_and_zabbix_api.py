"""Stage 3 tests: LLD presets (round-trip 6.0/6.4/7.0), Zabbix JSON-RPC client and Django endpoints."""

import json

import pytest

from core.adapters import export_xml, export_yaml, import_yaml
from core.catalog import get_lld_presets
from core.integrations import ZabbixApiClient, ZabbixApiError, normalize_zabbix_rpc_url
from studio.models import AuditLogEntry, ZabbixEnvironmentProfile


def test_normalize_zabbix_rpc_url():
    assert normalize_zabbix_rpc_url("https://zabbix.lab.local") == "https://zabbix.lab.local/api_jsonrpc.php"
    assert normalize_zabbix_rpc_url("http://192.168.1.50/zabbix/") == "http://192.168.1.50/zabbix/api_jsonrpc.php"
    assert normalize_zabbix_rpc_url("https://zbx.io/api_jsonrpc.php") == "https://zbx.io/api_jsonrpc.php"
    with pytest.raises(ZabbixApiError):
        normalize_zabbix_rpc_url("file:///etc/passwd")
    with pytest.raises(ZabbixApiError):
        normalize_zabbix_rpc_url("")


def test_zabbix_client_auth_adaptation_60_vs_70():
    seen_60 = []

    def transport_60(url, payload, headers):
        seen_60.append((payload, headers))
        if payload["method"] == "apiinfo.version":
            return {"jsonrpc": "2.0", "result": "6.0.34", "id": payload["id"]}
        if payload["method"] == "configuration.importcompare":
            return {"jsonrpc": "2.0", "result": {"templates": {"added": [{"name": "Demo"}]}}, "id": payload["id"]}
        return {"jsonrpc": "2.0", "result": [{"templateid": "1", "name": "T"}], "id": payload["id"]}

    c60 = ZabbixApiClient("http://lab.local/zabbix", token="tok-60", transport=transport_60)
    res60 = c60.test_connection()
    assert res60["version"] == "6.0.34"
    assert res60["export_version"] == "6.0"
    assert res60["authenticated"] is True
    # Zabbix 6.0 must send `auth` in body and NO Bearer header
    assert seen_60[1][0].get("auth") == "tok-60"
    assert "Authorization" not in seen_60[1][1]

    dry60 = c60.dry_run_import("zabbix_export:\n  version: '6.0'\n")
    assert dry60["ok"] is True
    assert "groups" in seen_60[2][0]["params"]["rules"]

    # Now Zabbix 7.0
    seen_70 = []

    def transport_70(url, payload, headers):
        seen_70.append((payload, headers))
        if payload["method"] == "apiinfo.version":
            return {"jsonrpc": "2.0", "result": "7.0.5", "id": payload["id"]}
        if payload["method"] == "configuration.importcompare":
            return {"jsonrpc": "2.0", "result": {"templates": {"updated": [{"name": "Demo"}]}}, "id": payload["id"]}
        return {"jsonrpc": "2.0", "result": True, "id": payload["id"]}

    c70 = ZabbixApiClient("https://proxmox-zbx.local", token="tok-70", transport=transport_70)
    dry70 = c70.dry_run_import("zabbix_export:\n  version: '7.0'\n")
    assert dry70["zabbix_version"] == "7.0.5"
    assert dry70["export_version"] == "7.0"
    # Zabbix 7.0 must use Authorization: Bearer header and NEVER include `auth` in JSON body
    assert seen_70[1][1].get("Authorization") == "Bearer tok-70"
    assert "auth" not in seen_70[1][0]
    assert "template_groups" in seen_70[1][0]["params"]["rules"]


def test_zabbix_client_propagates_rpc_errors():
    def bad_transport(url, payload, headers):
        if payload["method"] == "apiinfo.version":
            return {"jsonrpc": "2.0", "result": "7.0.4", "id": payload["id"]}
        return {
            "jsonrpc": "2.0",
            "error": {"code": -32602, "message": "Invalid params.", "data": "Invalid UUID format."},
            "id": payload["id"],
        }

    client = ZabbixApiClient("https://zbx.local", token="tok", transport=bad_transport)
    with pytest.raises(ZabbixApiError) as exc_info:
        client.dry_run_import("bad")
    assert "Invalid UUID format" in str(exc_info.value)


def test_all_lld_presets_export_and_roundtrip_all_versions():
    presets = get_lld_presets()
    assert len(presets) >= 5
    for preset in presets:
        tpl = {
            "name": f"Template {preset['title']}",
            "description": preset["description"],
            "groups": ["Templates/LLD"],
            "items": [],
            "triggers": [],
            "macros": preset["macros"],
            "discovery_rules": [preset["rule"]],
        }
        for ver in ("6.0", "6.4", "7.0"):
            raw_yaml = export_yaml(tpl, target_version=ver)
            raw_xml = export_xml(tpl, target_version=ver)
            assert "discovery_rules:" in raw_yaml
            assert "<discovery_rules>" in raw_xml
            reimported, warnings = import_yaml(raw_yaml)
            assert warnings == []
            assert len(reimported["discovery_rules"]) == 1
            assert len(reimported["discovery_rules"][0]["item_prototypes"]) == len(preset["rule"]["item_prototypes"])


@pytest.mark.django_db
def test_stage3_environments_dry_run_and_publish_guardrails(client, monkeypatch):
    # 1. LLD presets endpoint
    lld_res = client.get("/api/v1/lld/presets")
    assert lld_res.status_code == 200
    assert len(lld_res.json()["presets"]) >= 5

    # 2. Save Proxmox Lab profile (using env var reference, never plaintext token)
    monkeypatch.setenv("ZABBIX_PROXMOX_TEST_TOKEN", "secret-lab-token")
    env_res = client.post(
        "/api/v1/environments",
        data=json.dumps(
            {
                "name": "Proxmox Lab 7.0",
                "kind": "lab",
                "base_url": "http://192.168.10.20/zabbix",
                "zabbix_version": "7.0",
                "secret_env_var": "ZABBIX_PROXMOX_TEST_TOKEN",
                "verify_tls": False,
            }
        ),
        content_type="application/json",
    )
    assert env_res.status_code == 201
    lab_env = env_res.json()["environment"]
    assert lab_env["has_env_token"] is True

    # Also save a protected PROD profile (allow_direct_import defaults to False)
    prod_res = client.post(
        "/api/v1/environments",
        data=json.dumps(
            {
                "name": "Zabbix Prod",
                "kind": "prod",
                "base_url": "https://zabbix.empresa.local",
                "zabbix_version": "7.0",
                "secret_env_var": "ZABBIX_PROXMOX_TEST_TOKEN",
            }
        ),
        content_type="application/json",
    )
    assert prod_res.status_code == 201
    prod_env = prod_res.json()["environment"]
    assert prod_env["allow_direct_import"] is False

    # Mock ZabbixApiClient transport in studio.views
    calls = []

    def fake_make_client(profile, token):
        def fake_transport(url, payload, headers):
            calls.append((profile.name, payload["method"], headers.get("Authorization")))
            if payload["method"] == "apiinfo.version":
                return {"jsonrpc": "2.0", "result": "7.0.6", "id": payload["id"]}
            if payload["method"] == "template.get":
                return {"jsonrpc": "2.0", "result": [{"templateid": "101", "name": "Linux"}], "id": payload["id"]}
            if payload["method"] == "configuration.importcompare":
                return {"jsonrpc": "2.0", "result": {"templates": {"added": [{"name": "Lab Tpl"}]}}, "id": payload["id"]}
            if payload["method"] == "configuration.import":
                return {"jsonrpc": "2.0", "result": True, "id": payload["id"]}
            return {"jsonrpc": "2.0", "result": True, "id": payload["id"]}

        return ZabbixApiClient(profile.base_url, token=token, verify_tls=profile.verify_tls, transport=fake_transport)

    monkeypatch.setattr("studio.views._make_zabbix_client", fake_make_client)

    sample_tpl = {
        "name": "Lab Tpl",
        "version": "7.0",
        "items": [{"name": "CPU", "key_": "system.cpu.util", "value_type": "float"}],
    }

    # 3. Test connection
    tc_res = client.post(
        "/api/v1/zabbix/test-connection",
        data=json.dumps({"profile_id": lab_env["id"]}),
        content_type="application/json",
    )
    assert tc_res.status_code == 200
    assert tc_res.json()["authenticated"] is True
    assert tc_res.json()["version"] == "7.0.6"

    # 4. Dry-Run (importcompare)
    dr_res = client.post(
        "/api/v1/zabbix/dry-run",
        data=json.dumps({"profile_id": lab_env["id"], "template": sample_tpl}),
        content_type="application/json",
    )
    assert dr_res.status_code == 200
    assert dr_res.json()["ok"] is True
    assert "templates" in dr_res.json()["diff"]

    # 5. Publish to PROD must be denied (403) by policy guardrail
    prod_pub = client.post(
        "/api/v1/zabbix/publish",
        data=json.dumps({"profile_id": prod_env["id"], "template": sample_tpl, "confirm": True}),
        content_type="application/json",
    )
    assert prod_pub.status_code == 403
    assert prod_pub.json()["code"] == "policy_denied"

    # 6. Publish to LAB without confirm=true fails (400)
    lab_no_confirm = client.post(
        "/api/v1/zabbix/publish",
        data=json.dumps({"profile_id": lab_env["id"], "template": sample_tpl}),
        content_type="application/json",
    )
    assert lab_no_confirm.status_code == 400

    # 7. Publish to LAB with confirm=true runs importcompare + import + writes audit log
    lab_pub = client.post(
        "/api/v1/zabbix/publish",
        data=json.dumps({"profile_id": lab_env["id"], "template": sample_tpl, "confirm": True}),
        content_type="application/json",
    )
    assert lab_pub.status_code == 200
    assert lab_pub.json()["ok"] is True

    actions = set(AuditLogEntry.objects.values_list("action", flat=True))
    assert {"environment.save", "zabbix.dry_run", "zabbix.publish"} <= actions
    assert ZabbixEnvironmentProfile.objects.count() == 2
