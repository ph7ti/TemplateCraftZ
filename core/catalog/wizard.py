"""Step-by-step Guided Wizard generator for non-specialists.

Builds an anti-fatigue, ready-to-import Zabbix template from plain operational choices:
- Target asset type (Linux, Windows, HTTP API, SNMP/UPS/IoT, Custom Script)
- Workload profile (balanced 30m, heavy batch 2h + backup window, critical 15m)
- Optional operational modules (CPU, Disk I/O, Reboot, LLD Filesystems/Volumes/Services/Interfaces, TLS, Ping)
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List

from ..ir import SUPPORTED_VERSIONS, TemplateBuilderError, normalize_template, zabbix_uuid
from ..trigger_builder import compile_guided_trigger
from .lld_presets import get_lld_preset
from .recipes import get_recipe

_WORKLOAD_PROFILES = {
    "balanced": {
        "duration": "30m",
        "exclude_window": False,
        "label": "Equilibrado (sustentado por 30m)",
    },
    "heavy_batch": {
        "duration": "2h",
        "exclude_window": True,
        "exclude_start": "01:00",
        "exclude_end": "05:00",
        "label": "Workload pesado / Batch / ETL (2h + ignora janela 01:00–05:00)",
    },
    "critical_realtime": {
        "duration": "15m",
        "exclude_window": False,
        "label": "Crítico / Tempo real (sustentado por 15m)",
    },
}


def _merge_entities(target: Dict[str, Any], source: Dict[str, Any]) -> None:
    existing_keys = {i["key_"] for i in target["items"]}
    existing_macros = {m["macro"] for m in target["macros"]}
    existing_lld = {r["key_"] for r in target["discovery_rules"]}

    for item in source.get("items") or []:
        if item["key_"] not in existing_keys:
            copy = deepcopy(item)
            copy["id"] = copy["uuid"] = zabbix_uuid()
            target["items"].append(copy)
            existing_keys.add(item["key_"])

    for trig in source.get("triggers") or []:
        copy = deepcopy(trig)
        copy["id"] = copy["uuid"] = zabbix_uuid()
        target["triggers"].append(copy)

    for macro in source.get("macros") or []:
        if macro["macro"] not in existing_macros:
            target["macros"].append(deepcopy(macro))
            existing_macros.add(macro["macro"])

    for rule in source.get("discovery_rules") or []:
        if rule["key_"] not in existing_lld:
            copy = deepcopy(rule)
            copy["id"] = copy["uuid"] = zabbix_uuid()
            target["discovery_rules"].append(copy)
            existing_lld.add(rule["key_"])


def _merge_lld_preset(target: Dict[str, Any], preset_id: str) -> None:
    preset = get_lld_preset(preset_id)
    if not preset:
        return
    _merge_entities(
        target,
        {"discovery_rules": [preset["rule"]], "macros": preset.get("macros", [])},
    )


def generate_wizard_template(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Generate a calibrated canonical IR template from wizard answers."""
    if not isinstance(spec, dict):
        raise TemplateBuilderError("Especificação do assistente inválida")

    asset = str(spec.get("asset") or "linux").strip().lower()
    profile_key = str(spec.get("workload_profile") or "balanced").strip().lower()
    if profile_key not in _WORKLOAD_PROFILES:
        profile_key = "balanced"
    profile = _WORKLOAD_PROFILES[profile_key]

    version = str(spec.get("version") or "7.0").strip()
    if version not in SUPPORTED_VERSIONS:
        version = "7.0"

    default_names = {
        "linux": "Template Linux Operacional",
        "windows": "Template Windows Operacional",
        "http_api": "Template API REST Operacional",
        "snmp_device": "Template Equipamento SNMP",
        "custom": "Template Ativo Customizado",
    }
    name = str(spec.get("name") or default_names.get(asset, "Template Operacional")).strip()
    modules = set(spec.get("modules") or [])

    group_map = {
        "linux": ["Templates/Operating systems"],
        "windows": ["Templates/Operating systems"],
        "http_api": ["Templates/Applications"],
        "snmp_device": ["Templates/Network devices"],
        "custom": ["Templates/Custom"],
    }

    tpl: Dict[str, Any] = {
        "name": name,
        "template": name,
        "description": f"Gerado pelo Assistente TemplateCraftZ ({asset} · perfil: {profile['label']}).",
        "version": version,
        "groups": group_map.get(asset, ["Templates/Custom"]),
        "items": [],
        "triggers": [],
        "macros": [],
        "discovery_rules": [],
    }

    # Core asset recipes
    if asset == "linux":
        if not modules or "cpu" in modules:
            _merge_entities(tpl, get_recipe("linux-cpu") or {})
        if "disk_io" in modules:
            _merge_entities(tpl, get_recipe("disk-io-sustained") or {})
        if "filesystems_lld" in modules:
            _merge_lld_preset(tpl, "lld-linux-filesystems")
        if "reboot" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [
                        {
                            "name": "System uptime",
                            "key_": "system.uptime",
                            "type": "Zabbix agent",
                            "value_type": "unsigned",
                            "interval": "5m",
                            "units": "uptime",
                            "description": "Tempo desde o último boot",
                        },
                        {
                            "name": "Kernel panic / OOM events",
                            "key_": "log[/var/log/syslog,kernel panic|Out of memory|watchdog]",
                            "type": "Zabbix agent (active)",
                            "value_type": "log",
                            "interval": "1m",
                            "description": "Eventos de queda não planejada no syslog",
                        },
                    ],
                    "triggers": [
                        {
                            "name": "Queda não programada / Kernel Panic ou OOM detectado",
                            "expression": "nodata(/TEMPLATE/log[/var/log/syslog,kernel panic|Out of memory|watchdog],30m)=0",
                            "priority": "high",
                            "manual_close": True,
                            "description": "Indício de reinício forçado sem intervenção humana limpa.",
                        }
                    ],
                },
            )
    elif asset == "windows":
        if not modules or "cpu" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [
                        {
                            "name": "CPU utilization",
                            "key_": r'perf_counter_en["\Processor Information(_Total)\% Processor Time"]',
                            "type": "Zabbix agent",
                            "value_type": "float",
                            "interval": "1m",
                            "units": "%",
                            "description": "Uso total de CPU no Windows",
                        }
                    ],
                    "triggers": [
                        {
                            "name": "CPU sustentada acima de {$CPU.UTIL.CRIT}% por {$CPU.UTIL.DURATION}",
                            "expression": r'min(/TEMPLATE/perf_counter_en["\Processor Information(_Total)\% Processor Time"],{$CPU.UTIL.DURATION})>{$CPU.UTIL.CRIT}',
                            "recovery_mode": "recovery_expression",
                            "recovery_expression": r'max(/TEMPLATE/perf_counter_en["\Processor Information(_Total)\% Processor Time"],10m)<{$CPU.UTIL.RECOVERY}',
                            "priority": "high",
                            "opdata": "CPU: {ITEM.LASTVALUE1}",
                        }
                    ],
                    "macros": [
                        {"macro": "{$CPU.UTIL.CRIT}", "value": "90", "description": "Limiar crítico de CPU (%)"},
                        {"macro": "{$CPU.UTIL.RECOVERY}", "value": "75", "description": "Limiar de recuperação de CPU (%)"},
                        {"macro": "{$CPU.UTIL.DURATION}", "value": profile["duration"], "description": "Duração sustentada antes de alertar"},
                    ],
                },
            )
        if "disk_io" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [
                        {
                            "name": "Disk time (% busy)",
                            "key_": r'perf_counter_en["\PhysicalDisk(_Total)\% Disk Time"]',
                            "type": "Zabbix agent",
                            "value_type": "float",
                            "interval": "1m",
                            "units": "%",
                            "description": "Percentual de tempo de disco ocupado",
                        }
                    ],
                    "triggers": [
                        {
                            "name": "I/O de disco sustentado acima de {$DISK.IO.CRIT}% por {$DISK.IO.DURATION}",
                            "expression": r'min(/TEMPLATE/perf_counter_en["\PhysicalDisk(_Total)\% Disk Time"],{$DISK.IO.DURATION})>{$DISK.IO.CRIT}',
                            "recovery_mode": "recovery_expression",
                            "recovery_expression": r'max(/TEMPLATE/perf_counter_en["\PhysicalDisk(_Total)\% Disk Time"],10m)<{$DISK.IO.RECOVERY}',
                            "priority": "average",
                            "opdata": "Disk Time: {ITEM.LASTVALUE1}",
                        }
                    ],
                    "macros": [
                        {"macro": "{$DISK.IO.CRIT}", "value": "85", "description": "Limiar crítico de I/O (%)"},
                        {"macro": "{$DISK.IO.RECOVERY}", "value": "65", "description": "Limiar de recuperação de I/O (%)"},
                        {"macro": "{$DISK.IO.DURATION}", "value": profile["duration"], "description": "Janela sustentada de I/O alto"},
                    ],
                },
            )
        if "reboot" in modules:
            _merge_entities(tpl, get_recipe("windows-unexpected-reboot") or {})
        if "filesystems_lld" in modules:
            _merge_lld_preset(tpl, "lld-windows-volumes")
        if "windows_services_lld" in modules:
            _merge_lld_preset(tpl, "lld-windows-services")
    elif asset == "http_api":
        _merge_entities(tpl, get_recipe("http-api-jsonpath") or {})
    elif asset == "snmp_device":
        _merge_entities(tpl, get_recipe("snmp-ups-sensor") or {})
        if "snmp_interfaces_lld" in modules:
            _merge_lld_preset(tpl, "lld-snmp-interfaces")
    else:
        _merge_entities(
            tpl,
            {
                "items": [
                    {
                        "name": "Métrica customizada (Script / UserParameter)",
                        "key_": "custom.check.value",
                        "type": "Zabbix agent",
                        "value_type": "float",
                        "interval": "1m",
                        "description": "Métrica coletada por script ou UserParameter customizado",
                    }
                ],
                "triggers": [
                    {
                        "name": "Métrica customizada acima de {$CUSTOM.CRIT} por {$CUSTOM.DURATION}",
                        "expression": "min(/TEMPLATE/custom.check.value,{$CUSTOM.DURATION})>{$CUSTOM.CRIT}",
                        "recovery_mode": "recovery_expression",
                        "recovery_expression": "max(/TEMPLATE/custom.check.value,10m)<{$CUSTOM.RECOVERY}",
                        "priority": "warning",
                    }
                ],
                "macros": [
                    {"macro": "{$CUSTOM.CRIT}", "value": "80", "description": "Limiar crítico"},
                    {"macro": "{$CUSTOM.RECOVERY}", "value": "65", "description": "Limiar de recuperação"},
                    {"macro": "{$CUSTOM.DURATION}", "value": profile["duration"], "description": "Duração sustentada"},
                ],
            },
        )

    # Cross-cutting optional modules
    if "tls" in modules:
        _merge_entities(tpl, get_recipe("tls-certificate") or {})
    if "ping" in modules:
        _merge_entities(tpl, get_recipe("network-ping") or {})

    # Apply workload duration macro & optional backup window exclusion to sustained triggers
    for macro in tpl["macros"]:
        if "DURATION" in macro["macro"]:
            macro["value"] = profile["duration"]

    if profile.get("exclude_window"):
        for trig in tpl["triggers"]:
            if "min(" in trig["expression"] and "time()" not in trig["expression"]:
                compiled = compile_guided_trigger(
                    {
                        "item_key": trig["expression"].split("/TEMPLATE/", 1)[1].split(",", 1)[0],
                        "mode": "sustained_above",
                        "threshold": trig["expression"].split(">", 1)[1].strip(),
                        "duration": trig["expression"].split(",", 1)[1].split(")", 1)[0].strip(),
                        "hysteresis_enabled": trig.get("recovery_mode") == "recovery_expression",
                        "recovery_threshold": trig.get("recovery_expression", "").split("<", 1)[-1].strip() if "<" in trig.get("recovery_expression", "") else "",
                        "recovery_duration": "10m",
                        "exclude_window_enabled": True,
                        "exclude_start": profile["exclude_start"],
                        "exclude_end": profile["exclude_end"],
                    }
                )
                trig["expression"] = compiled["expression"]
                trig["builder_meta"] = compiled["builder_meta"]

    return normalize_template(tpl)
