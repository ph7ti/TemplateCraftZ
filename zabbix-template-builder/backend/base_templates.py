"""Templates base de sistema operacional para o Zabbix Template Builder.

Cada base representa um template completo e editável, com itens, triggers e
macros comuns para Windows, Linux, BSD, macOS e appliances.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List


def _item(
    name: str,
    key: str,
    *,
    type_: str = "Zabbix agent",
    value_type: str = "unsigned",
    interval: str = "1m",
    units: str = "",
    history: str = "30d",
    trends: str = "90d",
    description: str = "",
) -> Dict[str, Any]:
    return {
        "name": name,
        "key_": key,
        "type": type_,
        "value_type": value_type,
        "data_type": "decimal",
        "interval": interval,
        "units": units,
        "history": history,
        "trends": trends,
        "description": description,
        "enabled": True,
    }


def _trigger(name: str, expression: str, priority: str, description: str = "") -> Dict[str, Any]:
    return {"name": name, "expression": expression, "priority": priority, "description": description, "enabled": True}


def _macro(macro: str, value: str, description: str) -> Dict[str, Any]:
    return {"macro": macro, "value": value, "description": description}


BASE_TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "base-linux",
        "title": "Linux",
        "description": "Template base para servidores Linux. Inclui CPU, memória, disco, rede, processos, arquivos e logs.",
        "items": [
            _item("CPU utilization", "system.cpu.util", value_type="float", units="%", description="Uso total de CPU"),
            _item("Load average (1m)", "system.cpu.load.avg1", value_type="float"),
            _item("Load average (5m)", "system.cpu.load.avg5", value_type="float"),
            _item("Load average (15m)", "system.cpu.load.avg15", value_type="float"),
            _item("Memory total", "vm.memory.size[total]", units="B"),
            _item("Memory available", "vm.memory.size[available]", units="B"),
            _item("Memory utilization", "vm.memory.util", value_type="float", units="%"),
            _item("Swap usage", "system.swap.size[,used]", units="B"),
            _item("Free disk space on /", "vfs.fs.size[/,free]", units="B", interval="5m"),
            _item("Disk usage on /", "vfs.fs.size[/,pused]", value_type="float", units="%", interval="5m"),
            _item("Inode usage on /", "vfs.fs.inode[/,pused]", value_type="float", units="%", interval="5m"),
            _item("Network incoming traffic on eth0", "net.if.in[eth0]", units="bps"),
            _item("Network outgoing traffic on eth0", "net.if.out[eth0]", units="bps"),
            _item("ICMP ping", "icmpping", type_="Simple check"),
            _item("ICMP loss", "icmppingloss", type_="Simple check", value_type="float", units="%"),
            _item("Number of processes", "proc.num[]"),
            _item("System uptime", "system.uptime", interval="5m"),
            _item("System local time", "system.localtime", type_="Zabbix agent (active)"),
            _item("Kernel version", "kernel.version", type_="Zabbix agent (active)", interval="1h"),
            _item("OS architecture", "system.uname", type_="Zabbix agent (active)", interval="1h"),
            _item("File open by /etc/passwd", "vfs.file.cksum[/etc/passwd]", interval="1h"),
            _item("Log errors in /var/log/syslog", "log[/var/log/syslog,error]", type_="Zabbix agent (active)", value_type="log", interval="1m"),
        ],
        "triggers": [
            _trigger("CPU utilization above {$CPU_WARN}%", "min(/TEMPLATE/system.cpu.util,5m)>{$CPU_WARN}", "warning"),
            _trigger("Memory utilization above {$MEM_WARN}%", "min(/TEMPLATE/vm.memory.util,5m)>{$MEM_WARN}", "average"),
            _trigger("Disk usage above {$DISK_WARN}%", "min(/TEMPLATE/vfs.fs.size[/,pused],10m)>{$DISK_WARN}", "high"),
            _trigger("Host unreachable by ICMP", "max(/TEMPLATE/icmpping,3m)=0", "disaster"),
            _trigger("High ICMP loss", "min(/TEMPLATE/icmppingloss,5m)>{$ICMP_LOSS_WARN}", "warning"),
        ],
        "macros": [
            _macro("{$CPU_WARN}", "85", "Limite de uso de CPU"),
            _macro("{$MEM_WARN}", "90", "Limite de uso de memória"),
            _macro("{$DISK_WARN}", "85", "Limite de uso de disco"),
            _macro("{$ICMP_LOSS_WARN}", "20", "Perda máxima de pacotes ICMP"),
        ],
    },
    {
        "id": "base-windows",
        "title": "Windows",
        "description": "Template base para Windows Server. Inclui CPU, memória, disco, rede, serviços, logs e uptime.",
        "items": [
            _item("CPU utilization", "perf_counter[\u005cProcessor(_Total)\u005c% Processor Time]", value_type="float", units="%"),
            _item("Memory utilization", "perf_counter[\u005cMemory\u005c% Committed Bytes In Use]", value_type="float", units="%"),
            _item("Free disk space on C:", "vfs.fs.size[C:,free]", units="B", interval="5m"),
            _item("Disk usage on C:", "vfs.fs.size[C:,pused]", value_type="float", units="%", interval="5m"),
            _item("Network incoming on loopback", "net.if.in[lo]", units="bps"),
            _item("Network outgoing on loopback", "net.if.out[lo]", units="bps"),
            _item("ICMP ping", "icmpping", type_="Simple check"),
            _item("System uptime", "system.uptime", interval="5m"),
            _item("Windows service state", "service.info[spooler,state]", interval="5m"),
            _item("Pending Windows updates", "wmi.getall[root\\cimv2,SELECT * FROM Win32_QuickFixEngineering]", type_="Zabbix agent (active)", interval="1h"),
            _item("Windows Defender status", "wmi.get[root\\cimv2,SELECT * FROM AntiVirusProduct]", type_="Zabbix agent (active)", interval="1h"),
            _item("Event log errors", "eventlog[Application,,,,Error]", type_="Zabbix agent (active)", value_type="log", interval="1m"),
            _item("OS version", "system.run[ver]", type_="Zabbix agent (active)", interval="1h"),
            _item("Disk read bytes on C:", "perf_counter[\u005cPhysicalDisk(_Total)\u005cDisk Read Bytes/sec]", interval="1m"),
            _item("Disk write bytes on C:", "perf_counter[\u005cPhysicalDisk(_Total)\u005cDisk Write Bytes/sec]", interval="1m"),
        ],
        "triggers": [
            _trigger("CPU utilization above {$CPU_WARN}%", "min(/TEMPLATE/perf_counter[\u005cProcessor(_Total)\u005c% Processor Time],5m)>{$CPU_WARN}", "warning"),
            _trigger("Memory utilization above {$MEM_WARN}%", "min(/TEMPLATE/perf_counter[\u005cMemory\u005c% Committed Bytes In Use],5m)>{$MEM_WARN}", "average"),
            _trigger("Disk C: usage above {$DISK_WARN}%", "min(/TEMPLATE/vfs.fs.size[C:,pused],10m)>{$DISK_WARN}", "high"),
            _trigger("Host unreachable by ICMP", "max(/TEMPLATE/icmpping,3m)=0", "disaster"),
            _trigger("Windows service stopped", "max(/TEMPLATE/service.info[spooler,state],5m)=0", "high"),
        ],
        "macros": [
            _macro("{$CPU_WARN}", "85", "Limite de uso de CPU"),
            _macro("{$MEM_WARN}", "90", "Limite de uso de memória"),
            _macro("{$DISK_WARN}", "85", "Limite de uso de disco"),
        ],
    },
    {
        "id": "base-macos",
        "title": "macOS",
        "description": "Template base para macOS. Inclui CPU, memória, disco, rede e processos.",
        "items": [
            _item("CPU utilization", "system.cpu.util", value_type="float", units="%"),
            _item("Load average (1m)", "system.cpu.load.avg1", value_type="float"),
            _item("Memory utilization", "vm.memory.util", value_type="float", units="%"),
            _item("Free disk space on /", "vfs.fs.size[/,free]", units="B", interval="5m"),
            _item("Disk usage on /", "vfs.fs.size[/,pused]", value_type="float", units="%", interval="5m"),
            _item("Network incoming on en0", "net.if.in[en0]", units="bps"),
            _item("Network outgoing on en0", "net.if.out[en0]", units="bps"),
            _item("ICMP ping", "icmpping", type_="Simple check"),
            _item("System uptime", "system.uptime", interval="5m"),
            _item("Number of processes", "proc.num[]"),
            _item("OS version", "system.run[sw_vers]", type_="Zabbix agent (active)", interval="1h"),
        ],
        "triggers": [
            _trigger("CPU utilization above {$CPU_WARN}%", "min(/TEMPLATE/system.cpu.util,5m)>{$CPU_WARN}", "warning"),
            _trigger("Memory utilization above {$MEM_WARN}%", "min(/TEMPLATE/vm.memory.util,5m)>{$MEM_WARN}", "average"),
            _trigger("Disk usage above {$DISK_WARN}%", "min(/TEMPLATE/vfs.fs.size[/,pused],10m)>{$DISK_WARN}", "high"),
            _trigger("Host unreachable by ICMP", "max(/TEMPLATE/icmpping,3m)=0", "disaster"),
        ],
        "macros": [
            _macro("{$CPU_WARN}", "85", "Limite de uso de CPU"),
            _macro("{$MEM_WARN}", "90", "Limite de uso de memória"),
            _macro("{$DISK_WARN}", "85", "Limite de uso de disco"),
        ],
    },
    {
        "id": "base-bsd",
        "title": "BSD / FreeBSD",
        "description": "Template base para FreeBSD e derivados. Inclui CPU, memória, disco, rede e processos.",
        "items": [
            _item("CPU utilization", "system.cpu.util", value_type="float", units="%"),
            _item("Load average (1m)", "system.cpu.load.avg1", value_type="float"),
            _item("Memory utilization", "vm.memory.util", value_type="float", units="%"),
            _item("Free disk space on /", "vfs.fs.size[/,free]", units="B", interval="5m"),
            _item("Disk usage on /", "vfs.fs.size[/,pused]", value_type="float", units="%", interval="5m"),
            _item("Network incoming on em0", "net.if.in[em0]", units="bps"),
            _item("Network outgoing on em0", "net.if.out[em0]", units="bps"),
            _item("ICMP ping", "icmpping", type_="Simple check"),
            _item("System uptime", "system.uptime", interval="5m"),
            _item("Number of processes", "proc.num[]"),
        ],
        "triggers": [
            _trigger("CPU utilization above {$CPU_WARN}%", "min(/TEMPLATE/system.cpu.util,5m)>{$CPU_WARN}", "warning"),
            _trigger("Memory utilization above {$MEM_WARN}%", "min(/TEMPLATE/vm.memory.util,5m)>{$MEM_WARN}", "average"),
            _trigger("Disk usage above {$DISK_WARN}%", "min(/TEMPLATE/vfs.fs.size[/,pused],10m)>{$DISK_WARN}", "high"),
            _trigger("Host unreachable by ICMP", "max(/TEMPLATE/icmpping,3m)=0", "disaster"),
        ],
        "macros": [
            _macro("{$CPU_WARN}", "85", "Limite de uso de CPU"),
            _macro("{$MEM_WARN}", "90", "Limite de uso de memória"),
            _macro("{$DISK_WARN}", "85", "Limite de uso de disco"),
        ],
    },
    {
        "id": "base-network",
        "title": "Rede / Appliance",
        "description": "Template base para switches, firewalls e appliances de rede via SNMP.",
        "items": [
            _item("SNMP agent availability", "zabbix[host,snmp,available]", type_="Simple check", interval="1m"),
            _item("ICMP ping", "icmpping", type_="Simple check"),
            _item("ICMP loss", "icmppingloss", type_="Simple check", value_type="float", units="%"),
            _item("Interface operational status", "ifoperstatus", type_="SNMP agent", interval="1m"),
            _item("Interface speed", "ifspeed", type_="SNMP agent", units="bps", interval="5m"),
            _item("Interface incoming traffic", "ifin", type_="SNMP agent", units="bps"),
            _item("Interface outgoing traffic", "ifout", type_="SNMP agent", units="bps"),
            _item("CPU utilization", "cpu.util", type_="SNMP agent", value_type="float", units="%"),
            _item("Memory utilization", "mem.util", type_="SNMP agent", value_type="float", units="%"),
            _item("System uptime", "sysuptime", type_="SNMP agent", interval="5m"),
            _item("System description", "sysdescr", type_="SNMP agent", interval="1h"),
        ],
        "triggers": [
            _trigger("Host unreachable by ICMP", "max(/TEMPLATE/icmpping,3m)=0", "disaster"),
            _trigger("Interface down", "max(/TEMPLATE/ifoperstatus,5m)=2", "high"),
            _trigger("High CPU on network device", "min(/TEMPLATE/cpu.util,5m)>{$CPU_WARN}", "warning"),
            _trigger("High memory on network device", "min(/TEMPLATE/mem.util,5m)>{$MEM_WARN}", "average"),
        ],
        "macros": [
            _macro("{$CPU_WARN}", "85", "Limite de CPU do appliance"),
            _macro("{$MEM_WARN}", "90", "Limite de memória do appliance"),
        ],
    },
]


def get_base_templates() -> List[Dict[str, Any]]:
    return deepcopy(BASE_TEMPLATES)


def get_base_template(template_id: str) -> Dict[str, Any] | None:
    for template in BASE_TEMPLATES:
        if template["id"] == template_id:
            return deepcopy(template)
    return None
