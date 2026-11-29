"""Curated Low-Level Discovery (LLD) presets ready to plug into any template.

Designed so non-specialists can add dynamic discovery of disks, filesystems,
SNMP interfaces or Windows services in 1 click — already equipped with anti-noise
regex filters, item prototypes and hysteresis trigger prototypes.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional

LLD_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "lld-linux-disks-io",
        "title": "Discos & I/O (Linux — vfs.dev.discovery)",
        "category": "linux",
        "description": "Descobre discos físicos ignorando loop/ram/dm e coleta taxa de leitura/escrita por segundo.",
        "rule": {
            "name": "Block devices discovery (I/O)",
            "key_": "vfs.dev.discovery",
            "type": "Zabbix agent",
            "interval": "1h",
            "lifetime": "7d",
            "description": "Descobre dispositivos de bloco físicos no Linux",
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
                    "name": "{#DEVNAME}: Disk read ops/s",
                    "key_": "vfs.dev.read[{#DEVNAME},operations]",
                    "type": "Zabbix agent",
                    "value_type": "float",
                    "interval": "1m",
                    "units": "ops/s",
                    "preprocessing": [{"type": "CHANGE_PER_SECOND", "parameters": []}],
                    "description": "Operações de leitura por segundo em {#DEVNAME}",
                },
                {
                    "name": "{#DEVNAME}: Disk write ops/s",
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
        },
        "macros": [
            {"macro": "{$DISK.DEV.NOT_MATCHES}", "value": "^(loop|ram|dm-|sr|fd)\\d*$", "description": "Dispositivos ignorados na descoberta LLD de discos"},
        ],
    },
    {
        "id": "lld-linux-filesystems",
        "title": "Partições / Filesystems (Linux — vfs.fs.discovery)",
        "category": "linux",
        "description": "Descobre montagens reais ignorando tmpfs/overlay/squashfs e alerta uso sustentado com histerese.",
        "rule": {
            "name": "Mounted filesystem discovery",
            "key_": "vfs.fs.discovery",
            "type": "Zabbix agent",
            "interval": "1h",
            "lifetime": "7d",
            "description": "Descobre partições montadas reais no Linux",
            "filter": {
                "evaltype": "AND_OR",
                "conditions": [
                    {
                        "macro": "{#FSTYPE}",
                        "value": "{$VFS.FS.FSTYPE.NOT_MATCHES}",
                        "operator": "NOT_MATCHES_REGEX",
                        "formulaid": "A",
                    }
                ],
            },
            "item_prototypes": [
                {
                    "name": "{#FSNAME}: Space utilization (%)",
                    "key_": "vfs.fs.size[{#FSNAME},pused]",
                    "type": "Zabbix agent",
                    "value_type": "float",
                    "interval": "5m",
                    "units": "%",
                    "description": "Percentual usado na partição {#FSNAME}",
                },
                {
                    "name": "{#FSNAME}: Free space",
                    "key_": "vfs.fs.size[{#FSNAME},free]",
                    "type": "Zabbix agent",
                    "value_type": "unsigned",
                    "interval": "5m",
                    "units": "B",
                    "description": "Espaço livre na partição {#FSNAME}",
                },
            ],
            "trigger_prototypes": [
                {
                    "name": "{#FSNAME}: Uso de disco acima de {$VFS.FS.PUSED.CRIT}%",
                    "expression": "min(/TEMPLATE/vfs.fs.size[{#FSNAME},pused],15m)>{$VFS.FS.PUSED.CRIT}",
                    "recovery_mode": "recovery_expression",
                    "recovery_expression": "max(/TEMPLATE/vfs.fs.size[{#FSNAME},pused],15m)<{$VFS.FS.PUSED.RECOVERY}",
                    "priority": "high",
                    "opdata": "Uso: {ITEM.LASTVALUE1}",
                    "description": "Espaço em disco saturado em {#FSNAME}.",
                }
            ],
        },
        "macros": [
            {"macro": "{$VFS.FS.FSTYPE.NOT_MATCHES}", "value": "^(tmpfs|devtmpfs|devpts|overlay|squashfs|proc|sysfs|autofs|fuse.*|cgroup.*)$", "description": "Tipos de filesystem ignorados pelo LLD"},
            {"macro": "{$VFS.FS.PUSED.CRIT}", "value": "85", "description": "Limiar crítico de uso de partição (%)"},
            {"macro": "{$VFS.FS.PUSED.RECOVERY}", "value": "80", "description": "Limiar de recuperação de partição (%)"},
        ],
    },
    {
        "id": "lld-windows-volumes",
        "title": "Volumes de Disco (Windows — vfs.fs.discovery)",
        "category": "windows",
        "description": "Descobre volumes NTFS/ReFS no Windows e cria alertas com histerese automaticamente.",
        "rule": {
            "name": "Windows volumes discovery",
            "key_": "vfs.fs.discovery",
            "type": "Zabbix agent",
            "interval": "1h",
            "lifetime": "7d",
            "description": "Descobre volumes locais NTFS/ReFS no Windows",
            "filter": {
                "evaltype": "AND_OR",
                "conditions": [
                    {
                        "macro": "{#FSTYPE}",
                        "value": "^(NTFS|ReFS)$",
                        "operator": "MATCHES_REGEX",
                        "formulaid": "A",
                    }
                ],
            },
            "item_prototypes": [
                {
                    "name": "{#FSNAME}: Space utilization (%)",
                    "key_": "vfs.fs.size[{#FSNAME},pused]",
                    "type": "Zabbix agent",
                    "value_type": "float",
                    "interval": "5m",
                    "units": "%",
                    "description": "Uso percentual do volume {#FSNAME}",
                }
            ],
            "trigger_prototypes": [
                {
                    "name": "Volume {#FSNAME}: Uso acima de {$DISK.UTIL.CRIT}%",
                    "expression": "min(/TEMPLATE/vfs.fs.size[{#FSNAME},pused],15m)>{$DISK.UTIL.CRIT}",
                    "recovery_mode": "recovery_expression",
                    "recovery_expression": "max(/TEMPLATE/vfs.fs.size[{#FSNAME},pused],15m)<{$DISK.UTIL.RECOVERY}",
                    "priority": "high",
                    "opdata": "Uso: {ITEM.LASTVALUE1}",
                }
            ],
        },
        "macros": [
            {"macro": "{$DISK.UTIL.CRIT}", "value": "85", "description": "Limiar crítico de espaço em disco (%)"},
            {"macro": "{$DISK.UTIL.RECOVERY}", "value": "80", "description": "Limiar de recuperação de espaço em disco (%)"},
        ],
    },
    {
        "id": "lld-windows-services",
        "title": "Serviços Automáticos (Windows — service.discovery)",
        "category": "windows",
        "description": "Descobre serviços Windows configurados como automáticos e alerta se pararem por mais de 5m.",
        "rule": {
            "name": "Windows automatic services discovery",
            "key_": "service.discovery",
            "type": "Zabbix agent",
            "interval": "1h",
            "lifetime": "7d",
            "description": "Descobre serviços Windows com startup automático",
            "filter": {
                "evaltype": "AND_OR",
                "conditions": [
                    {
                        "macro": "{#SERVICE.STARTUP}",
                        "value": "^0$",
                        "operator": "MATCHES_REGEX",
                        "formulaid": "A",
                    },
                    {
                        "macro": "{#SERVICE.NAME}",
                        "value": "{$SERVICE.NAME.NOT_MATCHES}",
                        "operator": "NOT_MATCHES_REGEX",
                        "formulaid": "B",
                    },
                ],
            },
            "item_prototypes": [
                {
                    "name": "Service {#SERVICE.DISPLAYNAME} state",
                    "key_": "service.info[{#SERVICE.NAME},state]",
                    "type": "Zabbix agent",
                    "value_type": "unsigned",
                    "interval": "1m",
                    "description": "Estado do serviço {#SERVICE.NAME} (0=Running)",
                }
            ],
            "trigger_prototypes": [
                {
                    "name": "Serviço Windows '{#SERVICE.DISPLAYNAME}' parado",
                    "expression": "min(/TEMPLATE/service.info[{#SERVICE.NAME},state],5m)<>0",
                    "priority": "high",
                    "description": "O serviço automático {#SERVICE.NAME} não está em execução há 5 minutos.",
                }
            ],
        },
        "macros": [
            {"macro": "{$SERVICE.NAME.NOT_MATCHES}", "value": "^(sppsvc|RemoteRegistry|edgeupdate|gupdate|MapsBroker|WbioSrvc)$", "description": "Serviços transitórios ignorados no LLD"},
        ],
    },
    {
        "id": "lld-snmp-interfaces",
        "title": "Interfaces de Rede (SNMP — IF-MIB)",
        "category": "snmp",
        "description": "Descobre interfaces de switches/firewalls via SNMP ignorando loopback e monitora status + tráfego bps.",
        "rule": {
            "name": "Network interfaces discovery (SNMP)",
            "key_": "net.if.discovery",
            "type": "SNMP agent",
            "snmp_oid": "discovery[{#IFOPERSTATUS},1.3.6.1.2.1.2.2.1.8,{#IFADMINSTATUS},1.3.6.1.2.1.2.2.1.7,{#IFNAME},1.3.6.1.2.1.31.1.1.1.1]",
            "interval": "1h",
            "lifetime": "7d",
            "description": "Descobre interfaces físicas via IF-MIB (compatível com Zabbix 6.0, 6.4 e 7.0)",
            "filter": {
                "evaltype": "AND_OR",
                "conditions": [
                    {
                        "macro": "{#IFADMINSTATUS}",
                        "value": "^1$",
                        "operator": "MATCHES_REGEX",
                        "formulaid": "A",
                    },
                    {
                        "macro": "{#IFNAME}",
                        "value": "{$NET.IF.IFNAME.NOT_MATCHES}",
                        "operator": "NOT_MATCHES_REGEX",
                        "formulaid": "B",
                    },
                ],
            },
            "item_prototypes": [
                {
                    "name": "Interface {#IFNAME}: Operational status",
                    "key_": "net.if.status[ifOperStatus.{#SNMPINDEX}]",
                    "type": "SNMP agent",
                    "snmp_oid": "1.3.6.1.2.1.2.2.1.8.{#SNMPINDEX}",
                    "value_type": "unsigned",
                    "interval": "1m",
                    "description": "Status operacional (1=up, 2=down)",
                },
                {
                    "name": "Interface {#IFNAME}: Bits received",
                    "key_": "net.if.in[ifHCInOctets.{#SNMPINDEX}]",
                    "type": "SNMP agent",
                    "snmp_oid": "1.3.6.1.2.1.31.1.1.1.6.{#SNMPINDEX}",
                    "value_type": "unsigned",
                    "interval": "1m",
                    "units": "bps",
                    "preprocessing": [
                        {"type": "CHANGE_PER_SECOND", "parameters": []},
                        {"type": "MULTIPLIER", "parameters": ["8"]},
                    ],
                    "description": "Tráfego de entrada em bps",
                },
            ],
            "trigger_prototypes": [
                {
                    "name": "Interface {#IFNAME}: Link DOWN",
                    "expression": "min(/TEMPLATE/net.if.status[ifOperStatus.{#SNMPINDEX}],3m)=2",
                    "priority": "high",
                    "description": "A interface {#IFNAME} está administrativamente ativa mas operacionalmente DOWN.",
                }
            ],
        },
        "macros": [
            {"macro": "{$NET.IF.IFNAME.NOT_MATCHES}", "value": "^(lo|Null|Loopback|docker|veth).*$", "description": "Interfaces virtuais/loopback ignoradas no LLD"},
        ],
    },
]


def get_lld_presets() -> List[Dict[str, Any]]:
    return deepcopy(LLD_PRESETS)


def get_lld_preset(preset_id: str) -> Optional[Dict[str, Any]]:
    for preset in LLD_PRESETS:
        if preset["id"] == preset_id:
            return deepcopy(preset)
    return None
