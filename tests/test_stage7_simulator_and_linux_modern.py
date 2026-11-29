"""Stage 7 tests: Anti-Fatigue Trigger Simulator + Modern Linux (journald/Alpine) reboot recipe."""

from __future__ import annotations

import json
import pytest
from django.test import Client

from core.catalog.wizard import generate_wizard_template, get_wizard_options
from core.simulator import list_simulation_scenarios, simulate_trigger


def _sustained_cpu_trigger(*, with_window: bool = False, with_hysteresis: bool = True):
    expr = "min(/TEMPLATE/system.cpu.util,{$CPU.UTIL.DURATION})>{$CPU.UTIL.CRIT}"
    if with_window:
        expr += " and (time()<010000 or time()>=050000)"
    return {
        "name": "CPU sustentada acima de {$CPU.UTIL.CRIT}% por {$CPU.UTIL.DURATION}",
        "expression": expr,
        "recovery_mode": "recovery_expression" if with_hysteresis else "expression",
        "recovery_expression": "max(/TEMPLATE/system.cpu.util,10m)<{$CPU.UTIL.RECOVERY}" if with_hysteresis else "",
        "priority": "high",
    }


DEFAULT_MACROS = [
    {"macro": "{$CPU.UTIL.CRIT}", "value": "90"},
    {"macro": "{$CPU.UTIL.RECOVERY}", "value": "75"},
    {"macro": "{$CPU.UTIL.DURATION}", "value": "30m"},
]


def test_simulator_short_spike_suppresses_sustained_trigger_vs_naive():
    res = simulate_trigger(
        _sustained_cpu_trigger(),
        macros=DEFAULT_MACROS,
        scenario_id="short_spike",
    )
    assert res["metrics"]["alerts_fired"] == 0
    assert res["metrics"]["naive_alerts_fired"] >= 1
    assert res["metrics"]["noise_reduction_pct"] == 100
    assert res["verdict"]["status"] == "protected"


def test_simulator_short_spike_warns_on_naive_last_trigger():
    naive_trig = {
        "name": "CPU instantânea",
        "expression": "last(/TEMPLATE/system.cpu.util)>90",
        "recovery_mode": "expression",
        "recovery_expression": "",
    }
    res = simulate_trigger(naive_trig, macros=[], scenario_id="short_spike")
    assert res["metrics"]["alerts_fired"] >= 1
    assert res["verdict"]["status"] == "warning"


def test_simulator_sustained_overload_fires_and_recovers():
    res = simulate_trigger(
        _sustained_cpu_trigger(),
        macros=DEFAULT_MACROS,
        scenario_id="sustained_overload",
    )
    assert res["metrics"]["alerts_fired"] == 1
    assert res["metrics"]["recoveries"] == 1
    assert res["verdict"]["status"] == "protected"
    assert any(ev["type"] == "problem" for ev in res["events"])
    assert any(ev["type"] == "recovery" for ev in res["events"])


def test_simulator_flapping_hysteresis_blocks_repeated_alerts():
    res = simulate_trigger(
        _sustained_cpu_trigger(with_hysteresis=True),
        macros=[
            {"macro": "{$CPU.UTIL.CRIT}", "value": "90"},
            {"macro": "{$CPU.UTIL.RECOVERY}", "value": "75"},
            {"macro": "{$CPU.UTIL.DURATION}", "value": "5m"},
        ],
        scenario_id="flapping_oscillation",
    )
    assert res["metrics"]["alerts_fired"] == 1
    assert res["metrics"]["naive_alerts_fired"] > 2
    assert res["verdict"]["status"] == "protected"


def test_simulator_backup_window_suppresses_night_workload():
    res = simulate_trigger(
        _sustained_cpu_trigger(with_window=True),
        macros=DEFAULT_MACROS,
        scenario_id="backup_window_load",
    )
    assert res["metrics"]["suppressed_minutes"] > 0
    assert res["metrics"]["alerts_fired"] == 1  # only the out-of-window incident fires
    assert res["verdict"]["status"] == "protected"
    assert res["excluded_window"]["excluded_start_hhmm"] == "01:00"
    assert res["excluded_window"]["excluded_end_hhmm"] == "05:00"


def test_simulator_macro_overrides_and_custom_scenario():
    trig = _sustained_cpu_trigger()
    # With 30m duration, a 10-minute spike does NOT fire
    res_safe = simulate_trigger(
        trig,
        macros=DEFAULT_MACROS,
        scenario_id="custom",
        custom_params={"baseline": 30, "peak_value": 97, "spike_minutes": 10, "start_hour": 14},
    )
    assert res_safe["metrics"]["alerts_fired"] == 0

    # Temporarily overriding duration macro to 5m causes the same 10-minute spike to fire
    res_short = simulate_trigger(
        trig,
        macros=DEFAULT_MACROS,
        scenario_id="custom",
        custom_params={"baseline": 30, "peak_value": 97, "spike_minutes": 10, "start_hour": 14},
        macro_overrides={"{$CPU.UTIL.DURATION}": "5m"},
    )
    assert res_short["metrics"]["alerts_fired"] == 1
    assert res_short["duration_minutes"] == 5


def test_simulator_linux_uptime_reboot_drop():
    tpl = generate_wizard_template({
        "asset": "linux",
        "workload": "balanced",
        "modules": ["reboot"],
        "name": "Linux Reboot Test",
        "version": "7.0",
    })
    reboot_trig = tpl["triggers"][0]
    res = simulate_trigger(reboot_trig, macros=tpl["macros"], scenario_id="reboot_drop")
    assert res["metrics"]["alerts_fired"] == 1
    assert res["threshold"] == 600.0  # 10m = 600s


def test_linux_wizard_reboot_is_journald_and_alpine_safe():
    opts = get_wizard_options()
    linux_asset = next(a for a in opts["assets"] if a["id"] == "linux")
    linux_mods = {m["id"]: m for m in linux_asset["modules"]}
    assert linux_mods["reboot"]["recommended"] is True
    assert linux_mods["syslog_crash"]["recommended"] is False

    tpl_default = generate_wizard_template({
        "asset": "linux",
        "workload": "balanced",
        "modules": ["cpu", "reboot"],
        "name": "Linux Moderno",
        "version": "7.0",
    })
    keys = [i["key_"] for i in tpl_default["items"]]
    assert "system.uptime" in keys
    assert not any("/var/log/syslog" in k for k in keys)
    assert any(m["macro"] == "{$SYSTEM.UPTIME.MIN}" for m in tpl_default["macros"])

    tpl_with_syslog = generate_wizard_template({
        "asset": "linux",
        "workload": "balanced",
        "modules": ["reboot", "syslog_crash"],
        "name": "Linux Syslog Optional",
        "version": "7.0",
    })
    assert any("{$SYSLOG.PATH}" in i["key_"] for i in tpl_with_syslog["items"])
    assert any(m["macro"] == "{$SYSLOG.PATH}" for m in tpl_with_syslog["macros"])


@pytest.mark.django_db
def test_stage7_django_simulator_endpoints():
    client = Client()
    r_sc = client.get("/api/v1/triggers/scenarios")
    assert r_sc.status_code == 200
    assert len(r_sc.json()["scenarios"]) >= 5

    r_sim = client.post(
        "/api/v1/triggers/simulate",
        data=json.dumps({
            "trigger": _sustained_cpu_trigger(with_window=True),
            "macros": DEFAULT_MACROS,
            "scenario_id": "backup_window_load",
        }),
        content_type="application/json",
    )
    assert r_sim.status_code == 200
    body = r_sim.json()
    assert body["metrics"]["suppressed_minutes"] > 0
    assert body["verdict"]["status"] == "protected"
    assert len(body["points"]) > 100
