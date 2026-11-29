"""Step-by-step Guided Wizard catalog & generator aligned with official Zabbix 7.0 templates.

Each asset type exposes ONLY the recommended modules that make technical sense for that
platform, grounded in official Zabbix 7.0 out-of-the-box templates:
- Linux: `Linux by Zabbix agent` + `Systemd by Zabbix agent 2`
- Windows: `Windows by Zabbix agent` (`perf_counter_en`, active `eventlog`, `service.discovery`)
- HTTP / Web / SaaS: `HTTP agent` + `Website certificate by Zabbix agent 2`
- SNMP / Network / UPS: `Network Generic Device by SNMP` + `Generic by SNMP`
- Custom / Script: `UserParameter`, `External check`, `Zabbix trapper`
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List

from ..ir import SUPPORTED_VERSIONS, TemplateBuilderError, normalize_template, zabbix_uuid
from ..trigger_builder import compile_guided_trigger
from .lld_presets import get_lld_preset
from .recipes import get_recipe

WIZARD_ASSETS: Dict[str, Dict[str, Any]] = {
    "linux": {
        "id": "linux",
        "label": "Servidor Linux (Zabbix Agent / Agent 2)",
        "official_ref": "Linux by Zabbix agent / Systemd by Zabbix agent 2",
        "default_name": "Template Linux Operacional",
        "groups": ["Templates/Operating systems"],
        "modules": [
            {"id": "cpu", "label": "CPU sustentada & Load Average", "hint": "system.cpu.util + load avg5 com histerese", "recommended": True},
            {"id": "memory", "label": "Memória RAM & Swap", "hint": "vm.memory.size[pused], available e swap pfree", "recommended": True},
            {"id": "disk_io", "label": "I/O de Disco sustentado + LLD", "hint": "iowait + vfs.dev.discovery (ignora loop/ram/dm)", "recommended": True},
            {"id": "filesystems_lld", "label": "Partições & Inodes (LLD)", "hint": "vfs.fs.discovery (pused + inodes, ignora tmpfs/overlay)", "recommended": True},
            {"id": "reboot", "label": "Reinicialização / Queda do Servidor (Uptime)", "hint": "system.uptime < {$SYSTEM.UPTIME.MIN} (manual_close) — 100% compatível com Debian 12, Ubuntu, Proxmox e Alpine", "recommended": True},
            {"id": "syslog_crash", "label": "Logs de Kernel Panic / OOM (rsyslog opcional)", "hint": "Opcional: requer rsyslog ativo e permissão de leitura em {$SYSLOG.PATH} (/var/log/syslog ou /var/log/messages)", "recommended": False},
            {"id": "systemd_lld", "label": "Serviços Systemd (Agent 2 LLD)", "hint": "systemd.unit.discovery (alerta serviços failed)", "recommended": False},
            {"id": "ping", "label": "Conectividade ICMP (Ping & Perda)", "hint": "icmpping + icmppingloss", "recommended": True},
        ],
    },
    "windows": {
        "id": "windows",
        "label": "Servidor Windows (Perf Counters EN + Event Log)",
        "official_ref": "Windows by Zabbix agent",
        "default_name": "Template Windows Operacional",
        "groups": ["Templates/Operating systems"],
        "modules": [
            {"id": "cpu", "label": "CPU sustentada & Fila de Processador", "hint": "perf_counter_en Processor Time + Processor Queue Length", "recommended": True},
            {"id": "memory", "label": "Memória Comprometida (%)", "hint": "perf_counter_en % Committed Bytes In Use com histerese", "recommended": True},
            {"id": "disk_io", "label": "I/O de Disco sustentado", "hint": "% Disk Time + Avg. Disk Queue Length", "recommended": True},
            {"id": "reboot", "label": "Reboot Inesperado (6008/41) vs. Manutenção (1074)", "hint": "eventlog[System] ativo separando queda súbita de manutenção", "recommended": True},
            {"id": "filesystems_lld", "label": "Volumes de Disco NTFS/ReFS (LLD)", "hint": "vfs.fs.discovery com alerta sustentado e histerese", "recommended": True},
            {"id": "windows_services_lld", "label": "Serviços Automáticos Windows (LLD)", "hint": "service.discovery filtrando serviços transitórios", "recommended": True},
            {"id": "ping", "label": "Conectividade ICMP (Ping)", "hint": "icmpping", "recommended": False},
        ],
    },
    "http_api": {
        "id": "http_api",
        "label": "API REST / Serviço Web / SaaS",
        "official_ref": "HTTP agent / Website certificate by Zabbix agent 2",
        "default_name": "Template API REST & Web",
        "groups": ["Templates/Applications"],
        "modules": [
            {"id": "http_json", "label": "Healthcheck HTTP + JSONPath", "hint": "Item master HTTP GET + dependente $.status", "recommended": True},
            {"id": "http_latency", "label": "Latência / Tempo de Resposta HTTP", "hint": "net.tcp.service.perf[http] com alerta sustentado", "recommended": True},
            {"id": "tls", "label": "Certificado TLS / Expiração SSL (Agent 2)", "hint": "web.certificate.get + validação + dias restantes", "recommended": True},
            {"id": "tcp_port", "label": "Disponibilidade Porta TCP", "hint": "net.tcp.service[tcp,,{$SERVICE.PORT}]", "recommended": False},
            {"id": "ping", "label": "Conectividade ICMP (Ping)", "hint": "icmpping", "recommended": False},
        ],
    },
    "snmp_device": {
        "id": "snmp_device",
        "label": "Equipamento SNMP (Switch / Firewall / UPS / Sensor)",
        "official_ref": "Network Generic Device by SNMP / Generic by SNMP",
        "default_name": "Template Equipamento SNMP",
        "groups": ["Templates/Network devices"],
        "modules": [
            {"id": "snmp_generic", "label": "Disponibilidade SNMP & MIB-II (Uptime / Descrição)", "hint": "zabbix[host,snmp,available], sysUpTime.0, sysDescr.0", "recommended": True},
            {"id": "snmp_interfaces_lld", "label": "Interfaces de Rede SNMP (IF-MIB LLD)", "hint": "net.if.discovery (ignora loopback, status + bps)", "recommended": True},
            {"id": "snmp_sensor", "label": "Sensor Ambiental / UPS (Temperatura OID)", "hint": "OID parametrizável + MULTIPLIER + histerese", "recommended": False},
            {"id": "ping", "label": "Conectividade ICMP (Ping & Perda)", "hint": "icmpping + icmppingloss", "recommended": True},
        ],
    },
    "custom": {
        "id": "custom",
        "label": "Ativo Customizado (Script / External / Trapper)",
        "official_ref": "External checks / Zabbix trapper / UserParameter",
        "default_name": "Template Ativo Customizado",
        "groups": ["Templates/Custom"],
        "modules": [
            {"id": "custom_userparam", "label": "Métrica via UserParameter (Agent)", "hint": "custom.check.value com janela sustentada e histerese", "recommended": True},
            {"id": "custom_external", "label": "External Check (Script no Server/Proxy)", "hint": "check_custom.sh[{HOST.CONN}]", "recommended": False},
            {"id": "custom_trapper", "label": "Eventos via Zabbix Trapper (zabbix_sender)", "hint": "custom.trap.event + trigger de evento recebido", "recommended": False},
            {"id": "tcp_port", "label": "Disponibilidade Porta TCP", "hint": "net.tcp.service[tcp,,{$SERVICE.PORT}]", "recommended": False},
            {"id": "ping", "label": "Conectividade ICMP (Ping)", "hint": "icmpping", "recommended": True},
        ],
    },
}

_WORKLOAD_PROFILES = {
    "balanced": {
        "id": "balanced",
        "duration": "30m",
        "exclude_window": False,
        "label": "Equilibrado — alerta após 30m sustentados + histerese",
    },
    "heavy_batch": {
        "id": "heavy_batch",
        "duration": "2h",
        "exclude_window": True,
        "exclude_start": "01:00",
        "exclude_end": "05:00",
        "label": "Workload pesado / Batch / ETL — alerta após 2h e ignora 01:00–05:00",
    },
    "critical_realtime": {
        "id": "critical_realtime",
        "duration": "15m",
        "exclude_window": False,
        "label": "Crítico / Tempo real — alerta após 15m sustentados",
    },
}


def get_wizard_options() -> Dict[str, Any]:
    """Return asset definitions, compatible modules per asset, and workload profiles."""
    return {
        "assets": [deepcopy(v) for v in WIZARD_ASSETS.values()],
        "workload_profiles": [deepcopy(v) for v in _WORKLOAD_PROFILES.values()],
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
    _merge_entities(target, {"discovery_rules": [preset["rule"]], "macros": preset.get("macros", [])})


def generate_wizard_template(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Generate a calibrated canonical IR template using only valid modules for the chosen asset."""
    if not isinstance(spec, dict):
        raise TemplateBuilderError("Especificação do assistente inválida")

    asset = str(spec.get("asset") or "linux").strip().lower()
    if asset not in WIZARD_ASSETS:
        raise TemplateBuilderError(f"Tipo de sistema inválido: {asset}", field="asset")
    asset_def = WIZARD_ASSETS[asset]

    profile_key = str(spec.get("workload_profile") or "balanced").strip().lower()
    profile = _WORKLOAD_PROFILES.get(profile_key, _WORKLOAD_PROFILES["balanced"])

    version = str(spec.get("version") or "7.0").strip()
    if version not in SUPPORTED_VERSIONS:
        version = "7.0"

    name = str(spec.get("name") or asset_def["default_name"]).strip()
    valid_mod_ids = {m["id"] for m in asset_def["modules"]}
    requested = spec.get("modules")
    if requested is None:
        modules = {m["id"] for m in asset_def["modules"] if m["recommended"]}
    else:
        modules = {m for m in requested if m in valid_mod_ids}
        if not modules:
            modules = {m["id"] for m in asset_def["modules"] if m["recommended"]}

    tpl: Dict[str, Any] = {
        "name": name,
        "template": name,
        "description": f"Gerado pelo Assistente TemplateCraftZ ({asset_def['label']} · base oficial: {asset_def['official_ref']} · perfil: {profile['label']}).",
        "version": version,
        "groups": list(asset_def["groups"]),
        "items": [],
        "triggers": [],
        "macros": [],
        "discovery_rules": [],
    }

    # --- LINUX ---
    if asset == "linux":
        if "cpu" in modules:
            _merge_entities(tpl, get_recipe("linux-cpu") or {})
        if "memory" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [
                        {"name": "Memory utilization", "key_": "vm.memory.size[pused]", "type": "Zabbix agent", "value_type": "float", "interval": "1m", "units": "%", "description": "Percentual de memória RAM utilizada"},
                        {"name": "Available memory", "key_": "vm.memory.size[available]", "type": "Zabbix agent", "value_type": "unsigned", "interval": "1m", "units": "B", "description": "Memória disponível estimada"},
                        {"name": "Free swap space (%)", "key_": "system.swap.size[,pfree]", "type": "Zabbix agent", "value_type": "float", "interval": "5m", "units": "%", "description": "Percentual de swap livre"},
                    ],
                    "triggers": [
                        {
                            "name": "Memória sustentada acima de {$MEM.UTIL.CRIT}% por {$MEM.UTIL.DURATION}",
                            "expression": "min(/TEMPLATE/vm.memory.size[pused],{$MEM.UTIL.DURATION})>{$MEM.UTIL.CRIT}",
                            "recovery_mode": "recovery_expression",
                            "recovery_expression": "max(/TEMPLATE/vm.memory.size[pused],10m)<{$MEM.UTIL.RECOVERY}",
                            "priority": "average",
                            "opdata": "Memória: {ITEM.LASTVALUE1}",
                        }
                    ],
                    "macros": [
                        {"macro": "{$MEM.UTIL.CRIT}", "value": "90", "description": "Limiar crítico de memória (%)"},
                        {"macro": "{$MEM.UTIL.RECOVERY}", "value": "80", "description": "Limiar de recuperação de memória (%)"},
                        {"macro": "{$MEM.UTIL.DURATION}", "value": profile["duration"], "description": "Duração sustentada de memória alta"},
                    ],
                },
            )
        if "disk_io" in modules:
            _merge_entities(tpl, get_recipe("disk-io-sustained") or {})
        if "filesystems_lld" in modules:
            _merge_lld_preset(tpl, "lld-linux-filesystems")
        if "systemd_lld" in modules:
            _merge_entities(
                tpl,
                {
                    "discovery_rules": [
                        {
                            "name": "Systemd services discovery (Agent 2)",
                            "key_": "systemd.unit.discovery[service]",
                            "type": "Zabbix agent",
                            "interval": "1h",
                            "lifetime": "7d",
                            "description": "Baseado no template oficial 'Systemd by Zabbix agent 2'",
                            "filter": {
                                "evaltype": "AND_OR",
                                "conditions": [
                                    {"macro": "{#UNIT.ACTIVESTATE}", "value": "^active$", "operator": "MATCHES_REGEX", "formulaid": "A"},
                                    {"macro": "{#UNIT.NAME}", "value": "{$SYSTEMD.NAME.SERVICE.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
                                ],
                            },
                            "item_prototypes": [
                                {
                                    "name": "{#UNIT.NAME}: Active state",
                                    "key_": "systemd.unit.info[{#UNIT.NAME},ActiveState]",
                                    "type": "Zabbix agent",
                                    "value_type": "character",
                                    "interval": "1m",
                                    "description": "Estado ativo da unidade systemd {#UNIT.NAME}",
                                }
                            ],
                            "trigger_prototypes": [
                                {
                                    "name": "Serviço systemd '{#UNIT.NAME}' fora do estado active",
                                    "expression": 'last(/TEMPLATE/systemd.unit.info[{#UNIT.NAME},ActiveState])<>"active"',
                                    "priority": "high",
                                }
                            ],
                        }
                    ],
                    "macros": [
                        {"macro": "{$SYSTEMD.NAME.SERVICE.NOT_MATCHES}", "value": "^(systemd-.*|user@.*)\\.service$", "description": "Serviços systemd ignorados na descoberta"},
                    ],
                },
            )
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
                            "interval": "1m",
                            "units": "uptime",
                            "description": "Tempo desde o último boot (portável em Debian 12/Proxmox, Ubuntu, RHEL e Alpine sem depender de rsyslog)",
                        },
                    ],
                    "triggers": [
                        {
                            "name": "Servidor reiniciado (uptime menor que {$SYSTEM.UPTIME.MIN})",
                            "expression": "last(/TEMPLATE/system.uptime)<{$SYSTEM.UPTIME.MIN}",
                            "priority": "warning",
                            "manual_close": True,
                            "opdata": "Uptime: {ITEM.LASTVALUE1}",
                            "description": "Detecta reinicialização recente sem depender de /var/log/syslog (compatível com systemd-journald e Alpine Linux). Use fechamento manual para registrar se foi manutenção ou queda inesperada.",
                        }
                    ],
                    "macros": [
                        {"macro": "{$SYSTEM.UPTIME.MIN}", "value": "10m", "description": "Uptime mínimo (s/m) abaixo do qual o servidor é sinalizado como recém-reiniciado"},
                    ],
                },
            )
        if "syslog_crash" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [
                        {
                            "name": "Kernel panic / OOM events (syslog)",
                            "key_": "log[{$SYSLOG.PATH},kernel panic|Out of memory|watchdog]",
                            "type": "Zabbix agent (active)",
                            "value_type": "log",
                            "interval": "1m",
                            "description": "Eventos de queda não programada no syslog (requer rsyslog ativo e usuário zabbix com permissão de leitura, ex.: grupo adm/wheel)",
                        },
                    ],
                    "triggers": [
                        {
                            "name": "Queda não programada / Kernel Panic ou OOM detectado no syslog",
                            "expression": "nodata(/TEMPLATE/log[{$SYSLOG.PATH},kernel panic|Out of memory|watchdog],30m)=0",
                            "priority": "high",
                            "manual_close": True,
                            "description": "Indício de kernel panic, OOM killer ou watchdog no arquivo {$SYSLOG.PATH}.",
                        }
                    ],
                    "macros": [
                        {"macro": "{$SYSLOG.PATH}", "value": "/var/log/syslog", "description": "Caminho do syslog no host (/var/log/syslog no Ubuntu/Debian com rsyslog, /var/log/messages no Alpine/RHEL)"},
                    ],
                },
            )

    # --- WINDOWS ---
    elif asset == "windows":
        if "cpu" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [
                        {"name": "CPU utilization", "key_": r'perf_counter_en["\Processor Information(_Total)\% Processor Time"]', "type": "Zabbix agent", "value_type": "float", "interval": "1m", "units": "%", "description": "Uso total de CPU (perf_counter_en independe do idioma do Windows)"},
                        {"name": "Processor queue length", "key_": r'perf_counter_en["\System\Processor Queue Length"]', "type": "Zabbix agent", "value_type": "float", "interval": "1m", "description": "Fila de threads aguardando CPU"},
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
        if "memory" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [
                        {"name": "Memory utilization", "key_": r'perf_counter_en["\Memory\% Committed Bytes In Use"]', "type": "Zabbix agent", "value_type": "float", "interval": "1m", "units": "%", "description": "Percentual de memória comprometida no Windows"},
                    ],
                    "triggers": [
                        {
                            "name": "Memória sustentada acima de {$MEM.UTIL.CRIT}% por {$MEM.UTIL.DURATION}",
                            "expression": r'min(/TEMPLATE/perf_counter_en["\Memory\% Committed Bytes In Use"],{$MEM.UTIL.DURATION})>{$MEM.UTIL.CRIT}',
                            "recovery_mode": "recovery_expression",
                            "recovery_expression": r'max(/TEMPLATE/perf_counter_en["\Memory\% Committed Bytes In Use"],10m)<{$MEM.UTIL.RECOVERY}',
                            "priority": "average",
                            "opdata": "Memória: {ITEM.LASTVALUE1}",
                        }
                    ],
                    "macros": [
                        {"macro": "{$MEM.UTIL.CRIT}", "value": "90", "description": "Limiar crítico de memória (%)"},
                        {"macro": "{$MEM.UTIL.RECOVERY}", "value": "80", "description": "Limiar de recuperação de memória (%)"},
                        {"macro": "{$MEM.UTIL.DURATION}", "value": profile["duration"], "description": "Duração sustentada de memória alta"},
                    ],
                },
            )
        if "disk_io" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [
                        {"name": "Disk time (% busy)", "key_": r'perf_counter_en["\PhysicalDisk(_Total)\% Disk Time"]', "type": "Zabbix agent", "value_type": "float", "interval": "1m", "units": "%", "description": "Percentual de tempo de disco ocupado"},
                        {"name": "Avg. Disk Queue Length", "key_": r'perf_counter_en["\PhysicalDisk(_Total)\Avg. Disk Queue Length"]', "type": "Zabbix agent", "value_type": "float", "interval": "1m", "description": "Tamanho médio da fila de disco"},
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

    # --- HTTP / API / WEB ---
    elif asset == "http_api":
        if "http_json" in modules:
            _merge_entities(tpl, get_recipe("http-api-jsonpath") or {})
        if "http_latency" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [
                        {"name": "HTTP service response time", "key_": "net.tcp.service.perf[http]", "type": "Simple check", "value_type": "float", "interval": "1m", "units": "s", "description": "Tempo de resposta HTTP"},
                    ],
                    "triggers": [
                        {
                            "name": "Latência HTTP sustentada acima de {$HTTP.LATENCY.CRIT}s por {$HTTP.LATENCY.DURATION}",
                            "expression": "min(/TEMPLATE/net.tcp.service.perf[http],{$HTTP.LATENCY.DURATION})>{$HTTP.LATENCY.CRIT}",
                            "recovery_mode": "recovery_expression",
                            "recovery_expression": "max(/TEMPLATE/net.tcp.service.perf[http],5m)<{$HTTP.LATENCY.RECOVERY}",
                            "priority": "warning",
                            "opdata": "Latência: {ITEM.LASTVALUE1}",
                        }
                    ],
                    "macros": [
                        {"macro": "{$HTTP.LATENCY.CRIT}", "value": "2", "description": "Latência máxima aceitável (s)"},
                        {"macro": "{$HTTP.LATENCY.RECOVERY}", "value": "1", "description": "Latência de recuperação (s)"},
                        {"macro": "{$HTTP.LATENCY.DURATION}", "value": "10m", "description": "Janela sustentada de latência alta"},
                    ],
                },
            )
        if "tls" in modules:
            _merge_entities(tpl, get_recipe("tls-certificate") or {})
        if "tcp_port" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [{"name": "TCP port availability", "key_": "net.tcp.service[tcp,,{$SERVICE.PORT}]", "type": "Simple check", "value_type": "unsigned", "interval": "1m", "description": "Testa porta TCP (1=up, 0=down)"}],
                    "triggers": [{"name": "Porta TCP {$SERVICE.PORT} indisponível", "expression": "max(/TEMPLATE/net.tcp.service[tcp,,{$SERVICE.PORT}],3m)=0", "priority": "high"}],
                    "macros": [{"macro": "{$SERVICE.PORT}", "value": "443", "description": "Porta TCP do serviço"}],
                },
            )

    # --- SNMP ---
    elif asset == "snmp_device":
        if "snmp_generic" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [
                        {"name": "SNMP agent availability", "key_": "zabbix[host,snmp,available]", "type": "Zabbix internal", "value_type": "unsigned", "interval": "1m", "description": "Disponibilidade do agente SNMP"},
                        {"name": "System uptime (SNMP)", "key_": "system.net.uptime[sysUpTime.0]", "type": "SNMP agent", "snmp_oid": "1.3.6.1.2.1.1.3.0", "value_type": "unsigned", "interval": "5m", "units": "uptime", "description": "Uptime via MIB-II"},
                        {"name": "System description (SNMP)", "key_": "system.descr[sysDescr.0]", "type": "SNMP agent", "snmp_oid": "1.3.6.1.2.1.1.1.0", "value_type": "character", "interval": "1h", "description": "Descrição de firmware/modelo"},
                        {"name": "System location (SNMP)", "key_": "system.location[sysLocation.0]", "type": "SNMP agent", "snmp_oid": "1.3.6.1.2.1.1.6.0", "value_type": "character", "interval": "1h", "description": "Localização física cadastrada no equipamento"},
                    ],
                    "triggers": [
                        {"name": "Agente SNMP indisponível por 5m", "expression": "max(/TEMPLATE/zabbix[host,snmp,available],5m)=0", "priority": "high"},
                    ],
                    "macros": [
                        {"macro": "{$SNMP_COMMUNITY}", "value": "public", "description": "Community SNMP v2c (sobrescrever por host ou usar SNMPv3)"},
                    ],
                },
            )
        if "snmp_interfaces_lld" in modules:
            _merge_lld_preset(tpl, "lld-snmp-interfaces")
        if "snmp_sensor" in modules:
            _merge_entities(tpl, get_recipe("snmp-ups-sensor") or {})

    # --- CUSTOM ---
    else:
        if "custom_userparam" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [{"name": "Métrica customizada (UserParameter)", "key_": "custom.check.value", "type": "Zabbix agent", "value_type": "float", "interval": "1m", "description": "Métrica coletada por UserParameter no agente"}],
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
        if "custom_external" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [{"name": "External check script", "key_": "check_custom.sh[{HOST.CONN}]", "type": "External check", "value_type": "float", "interval": "5m", "description": "Script executado no Zabbix Server/Proxy"}],
                    "triggers": [{"name": "External check falhou (retorno = 0)", "expression": "max(/TEMPLATE/check_custom.sh[{HOST.CONN}],10m)=0", "priority": "high"}],
                },
            )
        if "custom_trapper" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [{"name": "Eventos Zabbix Trapper", "key_": "custom.trap.event", "type": "Zabbix trapper", "value_type": "text", "interval": "0", "description": "Recebe alertas via zabbix_sender"}],
                    "triggers": [{"name": "Evento crítico recebido via Trapper", "expression": "nodata(/TEMPLATE/custom.trap.event,15m)=0", "priority": "average", "manual_close": True}],
                },
            )
        if "tcp_port" in modules:
            _merge_entities(
                tpl,
                {
                    "items": [{"name": "TCP port availability", "key_": "net.tcp.service[tcp,,{$SERVICE.PORT}]", "type": "Simple check", "value_type": "unsigned", "interval": "1m", "description": "Testa porta TCP (1=up, 0=down)"}],
                    "triggers": [{"name": "Porta TCP {$SERVICE.PORT} indisponível", "expression": "max(/TEMPLATE/net.tcp.service[tcp,,{$SERVICE.PORT}],3m)=0", "priority": "high"}],
                    "macros": [{"macro": "{$SERVICE.PORT}", "value": "8080", "description": "Porta TCP do ativo"}],
                },
            )

    # Cross-cutting Ping module (when selected and valid for that asset)
    if "ping" in modules:
        _merge_entities(tpl, get_recipe("network-ping") or {})
        if asset in {"linux", "snmp_device"}:
            _merge_entities(
                tpl,
                {
                    "items": [{"name": "ICMP loss", "key_": "icmppingloss", "type": "Simple check", "value_type": "float", "interval": "1m", "units": "%", "description": "Perda de pacotes ICMP"}],
                    "triggers": [{"name": "Perda elevada de pacotes ICMP (>{$ICMP.LOSS.WARN}%)", "expression": "min(/TEMPLATE/icmppingloss,5m)>{$ICMP.LOSS.WARN}", "priority": "warning"}],
                    "macros": [{"macro": "{$ICMP.LOSS.WARN}", "value": "20", "description": "Percentual máximo de perda ICMP"}],
                },
            )

    # Apply workload duration macro & optional backup window exclusion to sustained triggers
    for macro in tpl["macros"]:
        if "DURATION" in macro["macro"] and macro["macro"] != "{$HTTP.LATENCY.DURATION}":
            macro["value"] = profile["duration"]

    if profile.get("exclude_window"):
        for trig in tpl["triggers"]:
            if "min(" in trig["expression"] and "time()" not in trig["expression"] and "icmpping" not in trig["expression"]:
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
