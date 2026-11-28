from backend.base_templates import BASE_TEMPLATES, get_base_template, get_base_templates


def test_base_templates_cover_main_os():
    titles = {t["title"] for t in get_base_templates()}
    assert {"Linux", "Windows", "macOS", "BSD / FreeBSD", "Rede / Appliance"} <= titles


def test_linux_base_has_many_items():
    template = get_base_template("base-linux")
    assert template is not None
    assert len(template["items"]) >= 15
    assert any(i["key_"] == "system.cpu.util" for i in template["items"])
    assert any(i["key_"] == "vm.memory.util" for i in template["items"])


def test_windows_base_has_perf_counters():
    template = get_base_template("base-windows")
    assert template is not None
    assert any("perf_counter" in i["key_"] for i in template["items"])
    assert len(template["items"]) >= 10


def test_get_base_template_returns_copy():
    first = get_base_template("base-linux")
    assert first is not None
    first["items"].clear()
    second = get_base_template("base-linux")
    assert second is not None
    assert second["items"]
