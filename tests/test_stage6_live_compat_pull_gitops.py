"""Stage 6 tests: Zabbix 7.0 real-server regressions (UUIDv4, XML <template_group>), Pull & GitOps export."""

import json
from pathlib import Path

import pytest

from core.adapters import export_xml
from core.integrations import ZabbixApiClient
from core.ir import zabbix_uuid
from core.validator import is_valid_zabbix_uuid
from studio.models import AuditLogEntry


def test_deterministic_zabbix_uuid_is_strictly_rfc4122_v4():
    for seed in ("template-group:Templates/Operating systems", "item-legacy-123", "550e8400-e29b-41d4-a716-446655440000"):
        u = zabbix_uuid(seed)
        assert is_valid_zabbix_uuid(u), f"Not valid UUIDv4: {u}"
        assert u[12] == "4"
        assert u[16] in "89ab"
        assert u == zabbix_uuid(seed)  # deterministic


def test_xml_export_uses_template_group_tag_on_64_and_70():
    tpl = {
        "name": "XML Tag Regression",
        "groups": ["Templates/Operating systems"],
        "items": [{"name": "CPU", "key_": "system.cpu.util", "value_type": "float"}],
    }
    xml60 = export_xml(tpl, target_version="6.0")
    xml70 = export_xml(tpl, target_version="7.0")
    assert "<groups>" in xml60 and "<group>" in xml60
    assert "<template_groups>" in xml70 and "<template_group>" in xml70


@pytest.mark.django_db
def test_stage6_zabbix_pull_and_gitops_export(client, monkeypatch, tmp_path, settings):
    settings.BASE_DIR = tmp_path

    sample_official_yaml = """
zabbix_export:
  version: '7.0'
  template_groups:
    - uuid: 846977d1dfed4968bc5f8bdb363285bc
      name: 'Templates/Operating systems'
  templates:
    - uuid: 282b8693468941f9b03f444825151a1b
      template: 'Linux by Zabbix agent'
      name: 'Linux by Zabbix agent'
      groups:
        - name: 'Templates/Operating systems'
      items:
        - uuid: 4e1c2b3a4d5e4f708192a3b4c5d6e7f8
          name: 'CPU utilization'
          key: system.cpu.util
          delay: 1m
          history: 30d
          trends: 365d
          value_type: FLOAT
          units: '%'
"""

    def fake_make_client(profile, token):
        def transport(url, payload, headers):
            m = payload["method"]
            if m == "apiinfo.version":
                return {"jsonrpc": "2.0", "result": "7.0.32", "id": payload["id"]}
            if m == "template.get":
                return {
                    "jsonrpc": "2.0",
                    "result": [{"templateid": "10001", "host": "Linux by Zabbix agent", "name": "Linux by Zabbix agent"}],
                    "id": payload["id"],
                }
            if m == "configuration.export":
                return {"jsonrpc": "2.0", "result": sample_official_yaml, "id": payload["id"]}
            return {"jsonrpc": "2.0", "result": True, "id": payload["id"]}

        return ZabbixApiClient(profile.base_url, token=token, verify_tls=False, transport=transport)

    monkeypatch.setattr("studio.views._make_zabbix_client", fake_make_client)

    # 1. List remote templates
    list_res = client.post(
        "/api/v1/zabbix/templates",
        data=json.dumps({"base_url": "http://192.168.0.233/zabbix", "token": "tok", "search": "Linux"}),
        content_type="application/json",
    )
    assert list_res.status_code == 200
    assert list_res.json()["templates"][0]["templateid"] == "10001"

    # 2. Pull remote template as custom clone
    pull_res = client.post(
        "/api/v1/zabbix/pull",
        data=json.dumps({"base_url": "http://192.168.0.233/zabbix", "token": "tok", "templateid": "10001", "clone_as_custom": True}),
        content_type="application/json",
    )
    assert pull_res.status_code == 200
    pulled = pull_res.json()["template"]
    assert pulled["name"] == "Linux by Zabbix agent (Custom)"
    assert is_valid_zabbix_uuid(pulled["uuid"])
    assert pulled["uuid"] != "282b8693468941f9b03f444825151a1b"
    assert AuditLogEntry.objects.filter(action="zabbix.pull").exists()

    # 3. Save template & export GitOps YAML
    c_res = client.post("/api/v1/templates", data=json.dumps(pulled), content_type="application/json")
    assert c_res.status_code == 201
    tid = c_res.json()["template"]["id"]

    gitops_res = client.post(f"/api/v1/templates/{tid}/export-gitops?version=7.0")
    assert gitops_res.status_code == 200
    rel_path = gitops_res.json()["path"]
    exported_file = Path(tmp_path) / rel_path
    assert exported_file.exists()
    assert "zabbix_export:" in exported_file.read_text(encoding="utf-8")
    assert AuditLogEntry.objects.filter(action="template.export_gitops", target_id=tid).exists()


@pytest.mark.django_db
def test_stage6_direct_export_modes_create_overwrite_versioned(client, monkeypatch):
    existing_hosts = {}

    def fake_make_client(profile, token):
        def transport(url, payload, headers):
            m = payload["method"]
            if m == "apiinfo.version":
                return {"jsonrpc": "2.0", "result": "7.0.32", "id": payload["id"]}
            if m == "template.get":
                wanted = (payload["params"].get("filter") or {}).get("host") or []
                matches = [v for k, v in existing_hosts.items() if k in wanted]
                return {"jsonrpc": "2.0", "result": matches, "id": payload["id"]}
            if m == "configuration.export":
                tid = payload["params"]["options"]["templates"][0]
                for entry in existing_hosts.values():
                    if entry["templateid"] == tid:
                        return {"jsonrpc": "2.0", "result": entry["yaml"], "id": payload["id"]}
                return {"jsonrpc": "2.0", "result": "", "id": payload["id"]}
            if m == "configuration.importcompare":
                return {"jsonrpc": "2.0", "result": {"templates": {"added": []}}, "id": payload["id"]}
            if m == "configuration.import":
                import yaml as _yaml

                doc = _yaml.safe_load(payload["params"]["source"])
                t = doc["zabbix_export"]["templates"][0]
                existing_hosts[t["template"]] = {
                    "templateid": str(100 + len(existing_hosts)),
                    "host": t["template"],
                    "name": t["name"],
                    "uuid": t["uuid"],
                    "yaml": payload["params"]["source"],
                }
                return {"jsonrpc": "2.0", "result": True, "id": payload["id"]}
            return {"jsonrpc": "2.0", "result": True, "id": payload["id"]}

        return ZabbixApiClient(profile.base_url, token=token, verify_tls=False, transport=transport)

    monkeypatch.setattr("studio.views._make_zabbix_client", fake_make_client)

    tpl = {
        "name": "Template Export Modes",
        "version": "7.0",
        "items": [{"name": "Ping", "key_": "icmpping", "type": "Simple check"}],
        "triggers": [{"name": "Sem ping", "expression": "max(/TEMPLATE/icmpping,3m)=0", "priority": "high"}],
    }
    base = {"base_url": "http://192.168.0.233/zabbix", "token": "tok", "template": tpl, "confirm": True}

    # 1. create -> 200
    r1 = client.post("/api/v1/zabbix/publish", data=json.dumps({**base, "publish_mode": "create"}), content_type="application/json")
    assert r1.status_code == 200
    assert r1.json()["published_name"] == "Template Export Modes"

    # 2. create duplicate -> 409 Conflict
    r2 = client.post("/api/v1/zabbix/publish", data=json.dumps({**base, "publish_mode": "create"}), content_type="application/json")
    assert r2.status_code == 409
    assert r2.json()["code"] == "already_exists"

    # 3. overwrite -> 200 (reconciles remote UUIDs)
    r3 = client.post("/api/v1/zabbix/publish", data=json.dumps({**base, "publish_mode": "overwrite"}), content_type="application/json")
    assert r3.status_code == 200
    assert r3.json()["publish_mode"] == "overwrite"

    # 4. versioned -> 200 creates `v2`, then second versioned creates `v3`
    r4 = client.post("/api/v1/zabbix/publish", data=json.dumps({**base, "publish_mode": "versioned"}), content_type="application/json")
    assert r4.status_code == 200
    assert r4.json()["published_name"] == "Template Export Modes v2"

    r5 = client.post("/api/v1/zabbix/publish", data=json.dumps({**base, "publish_mode": "versioned"}), content_type="application/json")
    assert r5.status_code == 200
    assert r5.json()["published_name"] == "Template Export Modes v3"

