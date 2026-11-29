from backend.examples import EXAMPLES, get_example, get_examples
from core.adapters import export_yaml


def test_examples_are_not_empty():
    assert len(get_examples()) >= 6


def test_example_contains_required_entities_and_exports():
    for example in get_examples():
        assert example["title"]
        assert isinstance(example["items"], list)
        assert isinstance(example["triggers"], list)
        assert isinstance(example["macros"], list)
        payload = {
            "name": example["title"],
            "description": example["description"],
            "items": example["items"],
            "triggers": example["triggers"],
            "macros": example["macros"],
            "discovery_rules": example.get("discovery_rules", []),
        }
        assert "zabbix_export:" in export_yaml(payload, target_version="7.0")


def test_get_example_returns_copy():
    first = get_example("linux-cpu")
    assert first is not None
    first["items"].clear()
    second = get_example("linux-cpu")
    assert second is not None
    assert second["items"]
