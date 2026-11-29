from backend.base_templates import BASE_TEMPLATES, get_base_template, get_base_templates
from core.adapters import export_xml, export_yaml


def test_base_templates_cover_main_os():
    ids = {t["id"] for t in get_base_templates()}
    assert {"base-linux", "base-windows", "base-macos", "base-bsd", "base-network"} <= ids


def test_linux_base_has_many_items():
    template = get_base_template("base-linux")
    assert template is not None
    assert len(template["items"]) >= 15
    assert any(i["key_"] == "system.cpu.util" for i in template["items"])
    assert any(i["key_"] == "vm.memory.size[pused]" for i in template["items"])


def test_windows_base_has_perf_counters_and_reboot_separation():
    template = get_base_template("base-windows")
    assert template is not None
    assert any("perf_counter" in i["key_"] for i in template["items"])
    assert any("6008" in i["key_"] for i in template["items"])
    assert any("1074" in i["key_"] for i in template["items"])


def test_all_base_templates_export_valid_for_all_versions():
    for base in BASE_TEMPLATES:
        payload = {
            "name": base["title"],
            "description": base["description"],
            "groups": base.get("groups", ["Templates/Operating systems"]),
            "items": base["items"],
            "triggers": base["triggers"],
            "macros": base["macros"],
        }
        assert "zabbix_export:" in export_yaml(payload, target_version="6.0")
        assert "<zabbix_export>" in export_xml(payload, target_version="7.0")


def test_get_base_template_returns_copy():
    first = get_base_template("base-linux")
    assert first is not None
    first["items"].clear()
    second = get_base_template("base-linux")
    assert second is not None
    assert second["items"]
