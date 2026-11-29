"""Biblioteca de receitas componíveis (Anti-Fadiga + Hosts fora do padrão).

Cada receita pode ser usada para criar um novo template OU mesclada (merge) ao
template atual sem apagar os itens existentes.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional

RECIPES: List[Dict[str, Any]] = [
    {
        "id": "linux-cpu",
        "category": "operacional",
        "title": "CPU Sustentada (Linux)",
        "description": "Ignora picos legítimos de workload: alerta somente após CPU acima do limiar por X minutos/horas, com histerese.",
        "items": [
            {
                "name": "CPU utilization",
                "key_": "system.cpu.util",
                "type": "Zabbix agent",
                "value_type": "float",
                "interval": "1m",
                "units": "%",
                "history": "30d",
                "trends": "365d",
                "description": "Uso total de CPU (%)",
                "enabled": True,
            },
            {
                "name": "Load average (5m)",
                "key_": "system.cpu.load[all,avg5]",
                "type": "Zabbix agent",
                "value_type": "float",
                "interval": "1m",
                "history": "30d",
                "trends": "365d",
                "description": "Carga média de 5 minutos",
                "enabled": True,
            },
        ],
        "triggers": [
            {
                "name": "CPU sustentada acima de {$CPU.UTIL.CRIT}% por {$CPU.UTIL.DURATION}",
                "expression": "min(/TEMPLATE/system.cpu.util,{$CPU.UTIL.DURATION})>{$CPU.UTIL.CRIT}",
                "recovery_mode": "recovery_expression",
                "recovery_expression": "max(/TEMPLATE/system.cpu.util,10m)<{$CPU.UTIL.RECOVERY}",
                "priority": "high",
                "opdata": "Atual: {ITEM.LASTVALUE1}",
                "description": "Só aciona se a CPU permanecer saturada durante toda a janela {$CPU.UTIL.DURATION}.",
                "enabled": True,
            }
        ],
        "macros": [
            {"macro": "{$CPU.UTIL.CRIT}", "value": "90", "description": "Limiar crítico de CPU (%)"},
            {"macro": "{$CPU.UTIL.RECOVERY}", "value": "75", "description": "Limiar de recuperação de CPU (%)"},
            {"macro": "{$CPU.UTIL.DURATION}", "value": "30m", "description": "Duração sustentada antes de disparar (ex.: 30m, 2h)"},
        ],
    },
    {
        "id": "disk-io-sustained",
        "category": "operacional",
        "title": "I/O de Disco Sustentado (Linux + LLD)",
        "description": "Monitora iowait e descobre discos automaticamente (LLD) ignorando dispositivos virtuais/loop, alertando apenas saturação prolongada.",
        "items": [
            {
                "name": "CPU iowait time",
                "key_": "system.cpu.util[,iowait]",
                "type": "Zabbix agent",
                "value_type": "float",
                "interval": "1m",
                "units": "%",
                "history": "30d",
                "trends": "365d",
                "description": "Tempo de espera de CPU por I/O de disco",
                "enabled": True,
            }
        ],
        "triggers": [
            {
                "name": "I/O wait sustentado acima de {$CPU.IOWAIT.CRIT}% por {$DISK.IO.DURATION}",
                "expression": "min(/TEMPLATE/system.cpu.util[,iowait],{$DISK.IO.DURATION})>{$CPU.IOWAIT.CRIT}",
                "recovery_mode": "recovery_expression",
                "recovery_expression": "max(/TEMPLATE/system.cpu.util[,iowait],10m)<{$CPU.IOWAIT.RECOVERY}",
                "priority": "average",
                "opdata": "I/O wait: {ITEM.LASTVALUE1}",
                "description": "Evita alertas em rajadas curtas de backup ou batch.",
                "enabled": True,
            }
        ],
        "discovery_rules": [
            {
                "name": "Block devices discovery (I/O)",
                "key_": "vfs.dev.discovery",
                "type": "Zabbix agent",
                "interval": "1h",
                "lifetime": "7d",
                "description": "Descobre dispositivos de bloco ignorando loop/ram/dm.",
                "filter": {
                    "evaltype": "AND_OR",
                    "conditions": [
                        {
                            "macro": "{#DEVNAME}",
                            "value": "{$DISK.DEV.NOT_MATCHES}",
                            "operator": "NOT_MATCHES_REGEX",
                            "formulaid": "A",
                        }
                    ],
                },
                "item_prototypes": [
                    {
                        "name": "{#DEVNAME}: Disk read rate",
                        "key_": "vfs.dev.read[{#DEVNAME},operations]",
                        "type": "Zabbix agent",
                        "value_type": "float",
                        "interval": "1m",
                        "units": "ops/s",
                        "preprocessing": [{"type": "CHANGE_PER_SECOND", "parameters": []}],
                        "description": "Operações de leitura por segundo em {#DEVNAME}",
                    },
                    {
                        "name": "{#DEVNAME}: Disk write rate",
                        "key_": "vfs.dev.write[{#DEVNAME},operations]",
                        "type": "Zabbix agent",
                        "value_type": "float",
                        "interval": "1m",
                        "units": "ops/s",
                        "preprocessing": [{"type": "CHANGE_PER_SECOND", "parameters": []}],
                        "description": "Operações de escrita por segundo em {#DEVNAME}",
                    },
                ],
                "trigger_prototypes": [],
            }
        ],
        "macros": [
            {"macro": "{$CPU.IOWAIT.CRIT}", "value": "35", "description": "Limiar crítico de CPU iowait (%)"},
            {"macro": "{$CPU.IOWAIT.RECOVERY}", "value": "20", "description": "Limiar de recuperação de iowait (%)"},
            {"macro": "{$DISK.IO.DURATION}", "value": "45m", "description": "Janela sustentada de I/O alto antes de alertar"},
            {"macro": "{$DISK.DEV.NOT_MATCHES}", "value": "^(loop|ram|dm-|sr|fd)\\d*$", "description": "Regex de dispositivos ignorados na descoberta LLD"},
        ],
    },
    {
        "id": "windows-unexpected-reboot",
        "category": "operacional",
        "title": "Reboot Inesperado vs. Manutenção (Windows)",
        "description": "Separa queda súbita/sem intervenção humana (Event ID 6008 e Kernel-Power 41 → High) de reinício planejado por usuário (1074 → Info).",
        "items": [
            {
                "name": "Unexpected shutdown event (6008/41)",
                "key_": 'eventlog[System,,"Error|Critical",,^(6008|41)$,,skip]',
                "type": "Zabbix agent (active)",
                "value_type": "log",
                "interval": "1m",
                "history": "30d",
                "trends": "0",
                "description": "Captura desligamentos inesperados (6008) e perda súbita de energia/BSOD (41)",
                "enabled": True,
            },
            {
                "name": "Planned shutdown/reboot event (1074)",
                "key_": "eventlog[System,,,,^1074$,,skip]",
                "type": "Zabbix agent (active)",
                "value_type": "log",
                "interval": "1m",
                "history": "30d",
                "trends": "0",
                "description": "Captura reinicializações iniciadas por usuário ou aplicação",
                "enabled": True,
            },
        ],
        "triggers": [
            {
                "name": "Desligamento INESPERADO sem intervenção humana (Event ID 6008/41)",
                "expression": 'nodata(/TEMPLATE/eventlog[System,,"Error|Critical",,^(6008|41)$,,skip],30m)=0',
                "priority": "high",
                "manual_close": True,
                "description": "O Windows registrou desligamento abrupto/Kernel-Power. Requer investigação.",
                "enabled": True,
            },
            {
                "name": "Reinício planejado iniciado por usuário (Event ID 1074)",
                "expression": "nodata(/TEMPLATE/eventlog[System,,,,^1074$,,skip],15m)=0",
                "priority": "information",
                "manual_close": True,
                "description": "Reinício limpo iniciado por operador ou atualização programada.",
                "enabled": True,
            },
        ],
        "macros": [],
    },
    {
        "id": "http-api-jsonpath",
        "category": "nao-tradicional",
        "title": "API REST / Microserviço (HTTP + JSONPath)",
        "description": "Para hosts fora do padrão OS: consulta endpoint HTTP e extrai campos JSON via itens dependentes.",
        "items": [
            {
                "name": "API Health raw JSON",
                "key_": "custom.api.health.raw",
                "type": "HTTP agent",
                "value_type": "text",
                "interval": "1m",
                "history": "7d",
                "trends": "0",
                "description": "Payload bruto do endpoint de saúde da API",
                "http": {
                    "url": "{$API.HEALTH.URL}",
                    "request_method": "GET",
                    "status_codes": "200",
                    "timeout": "10s",
                },
                "enabled": True,
            },
            {
                "name": "API Health status",
                "key_": "custom.api.health.status",
                "type": "Dependent item",
                "value_type": "character",
                "interval": "0",
                "history": "30d",
                "trends": "0",
                "master_item_key": "custom.api.health.raw",
                "preprocessing": [
                    {"type": "JSONPATH", "parameters": ["$.status"]},
                    {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["10m"]},
                ],
                "description": "Status extraído do JSON da API (ex.: ok / healthy)",
                "enabled": True,
            },
        ],
        "triggers": [
            {
                "name": "API Health status diferente de '{$API.HEALTH.EXPECTED}'",
                "expression": 'last(/TEMPLATE/custom.api.health.status)<>"{$API.HEALTH.EXPECTED}"',
                "priority": "high",
                "opdata": "Status: {ITEM.LASTVALUE1}",
                "description": "O endpoint HTTP retornou status degradado ou inesperado.",
                "enabled": True,
            }
        ],
        "macros": [
            {"macro": "{$API.HEALTH.URL}", "value": "https://api.exemplo.interno/health", "description": "URL de healthcheck da API"},
            {"macro": "{$API.HEALTH.EXPECTED}", "value": "ok", "description": "Valor esperado no campo $.status"},
        ],
    },
    {
        "id": "snmp-ups-sensor",
        "category": "nao-tradicional",
        "title": "Equipamento SNMP (UPS / Sensor Ambiental)",
        "description": "Monitora temperatura/bateria de ativos fora do padrão (nobreak, ar-condicionado de datacenter, sensor IoT) via OID + multiplicador.",
        "items": [
            {
                "name": "Sensor temperature",
                "key_": "sensor.temperature[{$SENSOR.TEMP.OID}]",
                "type": "SNMP agent",
                "snmp_oid": "{$SENSOR.TEMP.OID}",
                "value_type": "float",
                "interval": "1m",
                "units": "°C",
                "history": "30d",
                "trends": "365d",
                "preprocessing": [{"type": "MULTIPLIER", "parameters": ["{$SENSOR.TEMP.MULTIPLIER}"]}],
                "description": "Temperatura do equipamento/ambiente ajustada pelo fator multiplicador (ex.: 0.1 para décimos de grau).",
                "enabled": True,
            }
        ],
        "triggers": [
            {
                "name": "Temperatura acima de {$SENSOR.TEMP.CRIT}°C por {$SENSOR.TEMP.DURATION}",
                "expression": "min(/TEMPLATE/sensor.temperature[{$SENSOR.TEMP.OID}],{$SENSOR.TEMP.DURATION})>{$SENSOR.TEMP.CRIT}",
                "recovery_mode": "recovery_expression",
                "recovery_expression": "max(/TEMPLATE/sensor.temperature[{$SENSOR.TEMP.OID}],10m)<{$SENSOR.TEMP.RECOVERY}",
                "priority": "high",
                "opdata": "Temp: {ITEM.LASTVALUE1}",
                "description": "Temperatura sustentada acima do limite operacional.",
                "enabled": True,
            }
        ],
        "macros": [
            {"macro": "{$SENSOR.TEMP.OID}", "value": "1.3.6.1.2.1.33.1.2.7.0", "description": "OID SNMP de temperatura (padrão UPS-MIB)"},
            {"macro": "{$SENSOR.TEMP.MULTIPLIER}", "value": "1", "description": "Multiplicador (use 0.1 se o equipamento retornar décimos de grau)"},
            {"macro": "{$SENSOR.TEMP.CRIT}", "value": "35", "description": "Temperatura crítica (°C)"},
            {"macro": "{$SENSOR.TEMP.RECOVERY}", "value": "30", "description": "Temperatura de recuperação (°C)"},
            {"macro": "{$SENSOR.TEMP.DURATION}", "value": "10m", "description": "Duração sustentada antes do alerta"},
        ],
    },
    {
        "id": "tls-certificate",
        "category": "nao-tradicional",
        "title": "Certificado TLS / Expiração SSL",
        "description": "Monitora validade de certificados HTTPS/TLS com alertas escalonados antes do vencimento.",
        "items": [
            {
                "name": "TLS certificate raw info",
                "key_": "web.certificate.get[{$CERT.HOST},{$CERT.PORT}]",
                "type": "Zabbix agent",
                "value_type": "text",
                "interval": "6h",
                "history": "7d",
                "trends": "0",
                "description": "JSON completo do certificado TLS obtido pelo Zabbix Agent 2",
                "enabled": True,
            },
            {
                "name": "TLS certificate expiration timestamp",
                "key_": "cert.not_after",
                "type": "Dependent item",
                "value_type": "unsigned",
                "interval": "0",
                "units": "unixtime",
                "master_item_key": "web.certificate.get[{$CERT.HOST},{$CERT.PORT}]",
                "preprocessing": [{"type": "JSONPATH", "parameters": ["$.x509.not_after.timestamp"]}],
                "description": "Timestamp Unix de expiração do certificado",
                "enabled": True,
            },
        ],
        "triggers": [
            {
                "name": "Certificado TLS de {$CERT.HOST} expira em menos de {$CERT.EXPIRY.WARN} dias",
                "expression": "(last(/TEMPLATE/cert.not_after)-now())/86400<{$CERT.EXPIRY.WARN}",
                "priority": "warning",
                "description": "Renove o certificado antes da expiração para evitar indisponibilidade.",
                "enabled": True,
            }
        ],
        "macros": [
            {"macro": "{$CERT.HOST}", "value": "{HOST.CONN}", "description": "Hostname/FQDN do certificado"},
            {"macro": "{$CERT.PORT}", "value": "443", "description": "Porta TLS"},
            {"macro": "{$CERT.EXPIRY.WARN}", "value": "30", "description": "Dias mínimos de antecedência para alertar"},
        ],
    },
    {
        "id": "network-ping",
        "category": "operacional",
        "title": "Ping / Conectividade ICMP",
        "description": "Checagem ICMP simples e perda de pacotes para qualquer ativo alcançável na rede.",
        "items": [
            {
                "name": "ICMP ping",
                "key_": "icmpping",
                "type": "Simple check",
                "value_type": "unsigned",
                "interval": "1m",
                "history": "30d",
                "trends": "90d",
                "description": "Disponibilidade via ICMP",
                "enabled": True,
            }
        ],
        "triggers": [
            {
                "name": "Host inacessível via ICMP",
                "expression": "max(/TEMPLATE/icmpping,3m)=0",
                "priority": "disaster",
                "description": "Host não responde ao ping por 3 minutos.",
                "enabled": True,
            }
        ],
        "macros": [],
    },
]


def get_recipes() -> List[Dict[str, Any]]:
    return deepcopy(RECIPES)


def get_recipe(recipe_id: str) -> Optional[Dict[str, Any]]:
    for recipe in RECIPES:
        if recipe["id"] == recipe_id:
            return deepcopy(recipe)
    return None
