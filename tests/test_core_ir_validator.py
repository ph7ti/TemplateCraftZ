"""Unit tests for canonical IR normalization, Zabbix key validation and anti-fatigue linter."""

import pytest

from core.ir import TemplateBuilderError, normalize_template, zabbix_uuid
from core.linter import lint_template
from core.validator import extract_expression_item_refs, is_valid_zabbix_uuid, validate_zabbix_key


@pytest.mark.parametrize(
    "key",
    [
        "system.cpu.util",
        "system.cpu.util[,iowait]",
        "vfs.fs.size[/,pused]",
        "vfs.fs.size[C:,free]",
        r'perf_counter_en["\Processor Information(_Total)\% Processor Time"]',
        r'perf_counter[\PhysicalDisk(_Total)\Disk Read Bytes/sec]',
        'eventlog[System,,"Error|Critical",,^(6008|41)$,,skip]',
        "wmi.getall[root\\cimv2,SELECT * FROM Win32_QuickFixEngineering]",
        "web.certificate.get[{$CERT.HOST},{$CERT.PORT}]",
        "vfs.dev.read[{#DEVNAME},operations]",
        "zabbix[host,snmp,available]",
    ],
)
def test_validate_zabbix_key_accepts_real_world_keys(key):
    ok, err = validate_zabbix_key(key)
    assert ok, f"Expected valid key '{key}', got error: {err}"


@pytest.mark.parametrize(
    "bad_key",
    [
        "",
        "bad key with spaces",
        "system.cpu.util[unclosed",
        "system.cpu.util]",
        'eventlog[System,"unclosed quote]',
        "system.cpu.util[a]extra",
    ],
)
def test_validate_zabbix_key_rejects_malformed_keys(bad_key):
    ok, _ = validate_zabbix_key(bad_key)
    assert not ok


def test_zabbix_uuid_is_always_32_lowercase_hex():
    u1 = zabbix_uuid()
    u2 = zabbix_uuid("item-abc123456789")
    u3 = zabbix_uuid("550e8400-e29b-41d4-a716-446655440000")
    assert is_valid_zabbix_uuid(u1)
    assert is_valid_zabbix_uuid(u2)
    assert u3 == "550e8400e29b41d4a716446655440000"
    # Deterministic for legacy IDs
    assert u2 == zabbix_uuid("item-abc123456789")


def test_extract_expression_item_refs_handles_brackets_and_quotes():
    expr = r'min(/Win Tpl/perf_counter_en["\Processor Information(_Total)\% Processor Time"],{$CPU.DUR})>{$CPU.CRIT} and max(/Win Tpl/icmpping,3m)=1'
    refs = extract_expression_item_refs(expr)
    assert ("Win Tpl", r'perf_counter_en["\Processor Information(_Total)\% Processor Time"]') in refs
    assert ("Win Tpl", "icmpping") in refs


def test_normalize_template_requires_recovery_expression_when_mode_enabled():
    with pytest.raises(TemplateBuilderError):
        normalize_template(
            {
                "name": "Bad Hysteresis",
                "items": [{"name": "CPU", "key_": "system.cpu.util"}],
                "triggers": [
                    {
                        "name": "CPU alta",
                        "expression": "min(/TEMPLATE/system.cpu.util,30m)>90",
                        "recovery_mode": "recovery_expression",
                        "recovery_expression": "",
                    }
                ],
            }
        )


def test_linter_flags_alert_fatigue_and_version_incompatibilities():
    tpl = {
        "name": "Noisy Template",
        "version": "6.0",
        "items": [
            {"name": "CPU", "key_": "system.cpu.util", "value_type": "float", "timeout": "15s"},
            {"name": "SNMP Walk", "key_": "snmp.walk", "type": "SNMP agent", "snmp_oid": "walk[1.3.6.1.2.1.2.2]"},
        ],
        "triggers": [
            {
                "name": "CPU pico instantaneo",
                "expression": "last(/TEMPLATE/system.cpu.util)>80",
                "priority": "high",
            },
            {
                "name": "Trigger item inexistente",
                "expression": "min(/TEMPLATE/missing.key,5m)>10",
                "priority": "warning",
            },
        ],
    }
    report = lint_template(tpl)
    codes = {f["code"] for f in report["findings"]}
    assert report["ok"] is False
    assert "trigger_unknown_item" in codes
    assert "volatile_last_function" in codes
    assert "missing_hysteresis" in codes
    assert "version_snmp_walk" in codes
    assert "version_item_timeout" in codes
