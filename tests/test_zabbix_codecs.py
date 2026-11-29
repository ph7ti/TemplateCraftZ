"""Multi-version (6.0 LTS, 6.4, 7.0 LTS) YAML and XML export/import round-trip tests."""

import xml.etree.ElementTree as ET

import pytest
import yaml

from core.adapters import export_xml, export_yaml, import_xml, import_yaml
from core.catalog import get_base_template, get_recipe
from core.validator import is_valid_zabbix_uuid


def rich_template():
    return {
        "name": "Template API & Disco Anti-Fadiga",
        "template": "Template API & Disco Anti-Fadiga",
        "description": "Template completo com HTTP, Dependent, JSONPath, Histerese e LLD",
        "version": "7.0",
        "groups": ["Templates/Applications", "Templates/Custom"],
        "tags": [{"tag": "tier", "value": "production"}],
        "items": [
            {
                "name": "API Health raw",
                "key_": "custom.api.health.raw",
                "type": "HTTP agent",
                "value_type": "text",
                "interval": "1m",
                "http": {
                    "url": "{$API.URL}",
                    "request_method": "GET",
                    "status_codes": "200",
                    "headers": [{"name": "Accept", "value": "application/json"}],
                },
            },
            {
                "name": "API Latency",
                "key_": "custom.api.latency",
                "type": "Dependent item",
                "value_type": "float",
                "interval": "0",
                "units": "ms",
                "master_item_key": "custom.api.health.raw",
                "preprocessing": [{"type": "JSONPATH", "parameters": ["$.latency_ms"]}],
            },
            {
                "name": "CPU util",
                "key_": "system.cpu.util",
                "type": "Zabbix agent",
                "value_type": "float",
                "interval": "1m",
                "units": "%",
                "timeout": "10s",
            },
        ],
        "triggers": [
            {
                "name": "CPU sustentada acima de {$CPU.CRIT}%",
                "expression": "min(/TEMPLATE/system.cpu.util,{$CPU.DUR})>{$CPU.CRIT}",
                "recovery_mode": "recovery_expression",
                "recovery_expression": "max(/TEMPLATE/system.cpu.util,10m)<{$CPU.REC}",
                "priority": "high",
                "opdata": "Atual: {ITEM.LASTVALUE1}",
                "manual_close": True,
                "tags": [{"tag": "scope", "value": "performance"}],
            },
            {
                "name": "Correlação CPU + Latência API",
                "expression": "min(/TEMPLATE/system.cpu.util,15m)>80 and min(/TEMPLATE/custom.api.latency,15m)>500",
                "priority": "disaster",
            },
        ],
        "macros": [
            {"macro": "{$API.URL}", "value": "https://api.local/health", "description": "Endpoint"},
            {"macro": "{$API.TOKEN}", "value": "secret-not-exported", "type": "secret", "description": "Token"},
            {"macro": "{$CPU.CRIT}", "value": "90", "description": "Limiar CPU"},
            {"macro": "{$CPU.REC}", "value": "75", "description": "Recuperação CPU"},
            {"macro": "{$CPU.DUR}", "value": "30m", "description": "Janela sustentada"},
        ],
        "discovery_rules": get_recipe("disk-io-sustained")["discovery_rules"],
    }


@pytest.mark.parametrize("version", ["6.0", "6.4", "7.0"])
def test_yaml_export_structure_and_roundtrip_all_versions(version):
    tpl = rich_template()
    raw_yaml = export_yaml(tpl, target_version=version)
    doc = yaml.safe_load(raw_yaml)

    root = doc["zabbix_export"]
    assert root["version"] == version

    # Multi-version group schema check
    if version == "6.0":
        assert "groups" in root
        assert "template_groups" not in root
        for g in root["groups"]:
            assert is_valid_zabbix_uuid(g["uuid"])
    else:
        assert "template_groups" in root
        assert "groups" not in root
        for g in root["template_groups"]:
            assert is_valid_zabbix_uuid(g["uuid"])

    exported_tpl = root["templates"][0]
    assert is_valid_zabbix_uuid(exported_tpl["uuid"])
    # /TEMPLATE/ placeholder must be resolved
    assert "/TEMPLATE/" not in raw_yaml
    assert "/Template API & Disco Anti-Fadiga/" in raw_yaml

    # Single-item trigger nested under item; multi-item trigger top-level
    cpu_item = next(i for i in exported_tpl["items"] if i["key"] == "system.cpu.util")
    assert len(cpu_item["triggers"]) == 1
    assert cpu_item["triggers"][0]["recovery_mode"] == "RECOVERY_EXPRESSION"
    assert cpu_item["triggers"][0]["manual_close"] == "YES"
    assert len(root["triggers"]) == 1
    assert "Correlação CPU + Latência API" in root["triggers"][0]["name"]

    # Zabbix 7.0 per-item timeout only emitted on 7.0
    if version == "7.0":
        assert cpu_item.get("timeout") == "10s"
    else:
        assert "timeout" not in cpu_item

    # Secret macro never leaks plaintext value
    secret_macro = next(m for m in exported_tpl["macros"] if m["macro"] == "{$API.TOKEN}")
    assert secret_macro["type"] == "SECRET_TEXT"
    assert "value" not in secret_macro

    # Round-trip import
    reimported, warnings = import_yaml(raw_yaml)
    assert warnings == []
    assert reimported["version"] == version
    assert len(reimported["items"]) == 3
    assert len(reimported["triggers"]) == 2
    assert len(reimported["discovery_rules"]) == 1
    assert len(reimported["discovery_rules"][0]["item_prototypes"]) == 2


@pytest.mark.parametrize("version", ["6.0", "6.4", "7.0"])
def test_xml_export_structure_and_roundtrip_all_versions(version):
    tpl = rich_template()
    raw_xml = export_xml(tpl, target_version=version)
    root = ET.fromstring(raw_xml)
    assert root.tag == "zabbix_export"
    assert root.findtext("version") == version
    assert "/TEMPLATE/" not in raw_xml

    reimported, warnings = import_xml(raw_xml)
    assert warnings == []
    assert reimported["version"] == version
    assert len(reimported["items"]) == 3
    assert len(reimported["triggers"]) == 2
    assert len(reimported["discovery_rules"]) == 1


def test_import_official_zabbix_70_yaml_sample():
    official_sample = """
zabbix_export:
  version: '7.0'
  template_groups:
    - uuid: 846977d1dfed4968bc5f8bdb363285bc
      name: 'Templates/Operating systems'
  templates:
    - uuid: 282b8693468941f9b03f444825151a1b
      template: 'Official Linux Sample'
      name: 'Official Linux Sample'
      groups:
        - name: 'Templates/Operating systems'
      items:
        - uuid: 4e1c2b3a4d5e6f708192a3b4c5d6e7f8
          name: 'CPU utilization'
          key: system.cpu.util
          delay: 1m
          history: 30d
          trends: 365d
          value_type: FLOAT
          units: '%'
          triggers:
            - uuid: 11112222333344445555666677778888
              expression: 'min(/Official Linux Sample/system.cpu.util,{$CPU.DUR})>{$CPU.CRIT}'
              recovery_mode: RECOVERY_EXPRESSION
              recovery_expression: 'max(/Official Linux Sample/system.cpu.util,10m)<75'
              name: 'High CPU utilization'
              priority: HIGH
      macros:
        - macro: '{$CPU.CRIT}'
          value: '90'
        - macro: '{$CPU.DUR}'
          value: '30m'
"""
    ir, warnings = import_yaml(official_sample)
    assert warnings == []
    assert ir["name"] == "Official Linux Sample"
    assert ir["uuid"] == "282b8693468941f9b03f444825151a1b"
    assert ir["items"][0]["value_type"] == "float"
    assert ir["triggers"][0]["priority"] == "high"
    assert ir["triggers"][0]["recovery_mode"] == "recovery_expression"


def test_windows_and_linux_base_templates_export_cleanly():
    for base_id in ("base-linux", "base-windows", "base-network"):
        base = get_base_template(base_id)
        tpl = {
            "name": base["title"],
            "description": base["description"],
            "groups": base["groups"],
            "items": base["items"],
            "triggers": base["triggers"],
            "macros": base["macros"],
        }
        for ver in ("6.0", "6.4", "7.0"):
            yaml_out = export_yaml(tpl, target_version=ver)
            xml_out = export_xml(tpl, target_version=ver)
            assert f"version: '{ver}'" in yaml_out or f'version: "{ver}"' in yaml_out or f"version: {ver}" in yaml_out
            assert f"<version>{ver}</version>" in xml_out
