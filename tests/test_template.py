import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.template import TemplateBuilderError, TemplateRepository, export_xml, export_yaml, validate_template


def sample_template():
    return {
        "name": "Template Demo",
        "description": "Template de exemplo",
        "version": "6.0",
        "groups": ["Templates/Demo"],
        "items": [
            {
                "name": "CPU load",
                "key_": "system.cpu.load",
                "type": "Zabbix agent",
                "value_type": "float",
                "data_type": "decimal",
                "interval": "1m",
                "units": "%",
                "history": "30d",
                "trends": "180d",
                "enabled": True,
            }
        ],
        "triggers": [
            {
                "name": "CPU alta",
                "expression": "last(/Template Demo/system.cpu.load)>90",
                "priority": "high",
                "enabled": True,
            }
        ],
        "macros": [{"macro": "{$CPU_WARN}", "value": "80", "description": "Limite de CPU"}],
    }


def test_validate_template_requires_name():
    with pytest.raises(TemplateBuilderError):
        validate_template({"name": ""})


def test_validate_template_rejects_duplicate_keys():
    tpl = sample_template()
    tpl["items"].append(dict(tpl["items"][0]))
    with pytest.raises(TemplateBuilderError):
        validate_template(tpl)


def test_export_yaml_contains_zabbix_root():
    content = export_yaml(sample_template())
    assert "zabbix_export:" in content
    assert "Template Demo" in content
    assert "system.cpu.load" in content


def test_export_xml_contains_expected_nodes():
    content = export_xml(sample_template())
    assert "<zabbix_export>" in content
    assert "<name>Template Demo</name>" in content
    assert "<key>system.cpu.load</key>" in content


def test_repository_crud(tmp_path):
    repo = TemplateRepository(tmp_path / "store.json")
    created = repo.create(sample_template())
    assert repo.get(created["id"]) is not None
    created["name"] = "Atualizado"
    updated = repo.update(created["id"], created)
    assert updated["name"] == "Atualizado"
    assert repo.delete(created["id"]) is True
    assert repo.get(created["id"]) is None
