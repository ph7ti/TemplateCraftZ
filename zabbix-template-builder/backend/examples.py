"""Biblioteca de exemplos prontos para o Zabbix Template Builder.

Cada receita contém itens, triggers e macros já preenchidos. O frontend
carrega estes objetos e permite duplicar/editar antes de salvar.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List

EXAMPLES: List[Dict[str, Any]] = [
    {
        "id": "linux-cpu",
        "title": "CPU Linux",
        "description": "Coleta de CPU, load average e trigger de saturação.",
        "items": [
            {
                "name": "CPU utilization",
                "key_": "system.cpu.util",
                "type": "Zabbix agent",
                "value_type": "float",
                "data_type": "decimal",
                "interval": "1m",
                "units": "%",
                "history": "30d",
                "trends": "180d",
                "enabled": True,
            },
            {
                "name": "Load average (1m)",
                "key_": "system.cpu.load.avg1",
                "type": "Zabbix agent",
                "value_type": "float",
                "data_type": "decimal",
                "interval": "1m",
                "history": "30d",
                "trends": "180d",
                "enabled": True,
            },
        ],
        "triggers": [
            {
                "name": "CPU utilization above {$CPU_WARN}%",
                "expression": "min(/TEMPLATE/system.cpu.util,5m)>{$CPU_WARN}",
                "priority": "warning",
                "description": "Uso de CPU acima do limite configurado.",
                "enabled": True,
            }
        ],
        "macros": [
            {"macro": "{$CPU_WARN}", "value": "85", "description": "Limite de alerta de CPU"}
        ],
    },
    {
        "id": "linux-memory",
        "title": "Memória Linux",
        "description": "Uso de memória e trigger de falta de memória disponível.",
        "items": [
            {
                "name": "Memory utilization",
                "key_": "vm.memory.util",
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
                "name": "Memory available below {$MEM_WARN}%",
                "expression": "max(/TEMPLATE/vm.memory.util,5m)>{$MEM_WARN}",
                "priority": "average",
                "description": "Memória disponível abaixo do limite.",
                "enabled": True,
            }
        ],
        "macros": [
            {"macro": "{$MEM_WARN}", "value": "90", "description": "Limite de uso de memória"}
        ],
    },
    {
        "id": "linux-disk",
        "title": "Disco Linux",
        "description": "Espaço livre em disco e trigger de disco cheio.",
        "items": [
            {
                "name": "Free disk space on /",
                "key_": "vfs.fs.size[/,free]",
                "type": "Zabbix agent",
                "value_type": "unsigned",
                "data_type": "decimal",
                "interval": "5m",
                "units": "B",
                "history": "90d",
                "trends": "365d",
                "enabled": True,
            },
            {
                "name": "Disk usage on /",
                "key_": "vfs.fs.size[/,pused]",
                "type": "Zabbix agent",
                "value_type": "float",
                "data_type": "decimal",
                "interval": "5m",
                "units": "%",
                "history": "90d",
                "trends": "365d",
                "enabled": True,
            },
        ],
        "triggers": [
            {
                "name": "Disk usage above {$DISK_WARN}%",
                "expression": "min(/TEMPLATE/vfs.fs.size[/,pused],10m)>{$DISK_WARN}",
                "priority": "high",
                "description": "Espaço em disco acima do limite.",
                "enabled": True,
            }
        ],
        "macros": [
            {"macro": "{$DISK_WARN}", "value": "85", "description": "Limite de uso de disco"}
        ],
    },
    {
        "id": "network-ping",
        "title": "Ping / conectividade",
        "description": "Checagem ICMP e trigger de host inacessível.",
        "items": [
            {
                "name": "ICMP ping",
                "key_": "icmpping",
                "type": "Simple check",
                "value_type": "unsigned",
                "data_type": "decimal",
                "interval": "1m",
                "history": "30d",
                "trends": "90d",
                "enabled": True,
            }
        ],
        "triggers": [
            {
                "name": "Host unreachable by ICMP",
                "expression": "max(/TEMPLATE/icmpping,3m)=0",
                "priority": "disaster",
                "description": "Host não responde ao ping.",
                "enabled": True,
            }
        ],
        "macros": [],
    },
    {
        "id": "service-http",
        "title": "Serviço HTTP",
        "description": "Resposta HTTP e trigger de indisponibilidade.",
        "items": [
            {
                "name": "HTTP service response time",
                "key_": "net.tcp.service.perf[http]",
                "type": "Simple check",
                "value_type": "float",
                "data_type": "decimal",
                "interval": "1m",
                "units": "s",
                "history": "30d",
                "trends": "90d",
                "enabled": True,
            }
        ],
        "triggers": [
            {
                "name": "HTTP service down",
                "expression": "max(/TEMPLATE/net.tcp.service.perf[http],3m)=0",
                "priority": "high",
                "description": "Serviço HTTP não responde.",
                "enabled": True,
            }
        ],
        "macros": [],
    },
    {
        "id": "process-count",
        "title": "Processos",
        "description": "Contagem de processos e trigger de processo parado.",
        "items": [
            {
                "name": "Process count for nginx",
                "key_": "proc.num[nginx]",
                "type": "Zabbix agent",
                "value_type": "unsigned",
                "data_type": "decimal",
                "interval": "1m",
                "history": "30d",
                "trends": "90d",
                "enabled": True,
            }
        ],
        "triggers": [
            {
                "name": "nginx process is down",
                "expression": "max(/TEMPLATE/proc.num[nginx],5m)=0",
                "priority": "high",
                "description": "Nenhum processo nginx encontrado.",
                "enabled": True,
            }
        ],
        "macros": [],
    },
]


def get_examples() -> List[Dict[str, Any]]:
    """Retorna cópias prontas para duplicar no frontend."""
    return deepcopy(EXAMPLES)


def get_example(example_id: str) -> Dict[str, Any] | None:
    for example in EXAMPLES:
        if example["id"] == example_id:
            return deepcopy(example)
    return None
