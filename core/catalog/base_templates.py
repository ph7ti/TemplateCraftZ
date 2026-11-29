"""Templates base de sistema operacional e rede calibrados com boas práticas anti-fadiga.

Todos os templates aqui seguem o Modelo Canônico IR, passam 100% na validação e
exportam arquivos importáveis para Zabbix 6.0 LTS, 6.4 e 7.0 LTS.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional


def _item(
    name: str,
    key: str,
    *,
    type_: str = "Zabbix agent",
    value_type: str = "unsigned",
    interval: str = "1m",
    units: str = "",
    history: str = "30d",
    trends: str = "365d",
    description: str = "",
    snmp_oid: str = "",
) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "name": name,
        "key_": key,
        "type": type_,
        "value_type": value_type,
        "interval": interval,
        "units": units,
        "history": history,
        "trends": "0" if value_type in {"character", "log", "text"} else trends,
        "description": description,
        "enabled": True,
    }
    if snmp_oid:
        out["snmp_oid"] = snmp_oid
    return out


def _trigger(
    name: str,
    expression: str,
    priority: str,
    *,
    description: str = "",
    recovery_expression: str = "",
    opdata: str = "",
    manual_close: bool = False,
) -> Dict[str, Any]:
    return {
        "name": name,
        "expression": expression,
        "priority": priority,
        "recovery_mode": "recovery_expression" if recovery_expression else "expression",
        "recovery_expression": recovery_expression,
        "opdata": opdata,
        "description": description,
        "manual_close": manual_close,
        "enabled": True,
    }


def _macro(macro: str, value: str, description: str) -> Dict[str, Any]:
    return {"macro": macro, "value": value, "type": "text", "description": description}


BASE_TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "base-linux",
        "title": "Linux (Operação Anti-Fadiga)",
        "groups": ["Templates/Operating systems"],
        "description": "Template base Linux calibrado para operação real: CPU e I/O sustentados com histerese, memória, disco, rede, ICMP e uptime.",
        "items": [
            _item("CPU utilization", "system.cpu.util", value_type="float", units="%", description="Uso total de CPU (%)"),
            _item("CPU iowait time", "system.cpu.util[,iowait]", value_type="float", units="%", description="Percentual de tempo da CPU aguardando I/O de disco"),
            _item("Load average (1m)", "system.cpu.load[all,avg1]", value_type="float", description="Carga média de 1 minuto"),
            _item("Load average (5m)", "system.cpu.load[all,avg5]", value_type="float", description="Carga média de 5 minutos"),
            _item("Load average (15m)", "system.cpu.load[all,avg15]", value_type="float", description="Carga média de 15 minutos"),
            _item("Memory total", "vm.memory.size[total]", units="B", description="Memória RAM total"),
            _item("Memory available", "vm.memory.size[available]", units="B", description="Memória RAM disponível"),
            _item("Memory utilization", "vm.memory.size[pused]", value_type="float", units="%", description="Percentual de memória utilizada"),
            _item("Swap usage", "system.swap.size[,used]", units="B", description="Swap utilizado"),
            _item("Free disk space on /", "vfs.fs.size[/,free]", units="B", interval="5m", description="Espaço livre na raiz /"),
            _item("Disk usage on /", "vfs.fs.size[/,pused]", value_type="float", units="%", interval="5m", description="Uso percentual do filesystem /"),
            _item("Inode usage on /", "vfs.fs.inode[/,pused]", value_type="float", units="%", interval="5m", description="Uso percentual de inodes em /"),
            _item("Network incoming traffic on eth0", "net.if.in[eth0]", units="bps", description="Tráfego de entrada em eth0"),
            _item("Network outgoing traffic on eth0", "net.if.out[eth0]", units="bps", description="Tráfego de saída em eth0"),
            _item("ICMP ping", "icmpping", type_="Simple check", description="Disponibilidade via ICMP"),
            _item("ICMP loss", "icmppingloss", type_="Simple check", value_type="float", units="%", description="Perda de pacotes ICMP"),
            _item("Number of processes", "proc.num[]", description="Quantidade total de processos ativos"),
            _item("System uptime", "system.uptime", interval="5m", units="uptime", description="Tempo desde o último boot"),
            _item("OS architecture", "system.uname", type_="Zabbix agent (active)", value_type="character", interval="1h", description="Kernel e arquitetura do SO"),
        ],
        "triggers": [
            _trigger(
                "CPU sustentada acima de {$CPU.UTIL.CRIT}% por {$CPU.UTIL.DURATION}",
                "min(/TEMPLATE/system.cpu.util,{$CPU.UTIL.DURATION})>{$CPU.UTIL.CRIT}",
                "high",
                recovery_expression="max(/TEMPLATE/system.cpu.util,10m)<{$CPU.UTIL.RECOVERY}",
                opdata="Atual: {ITEM.LASTVALUE1}",
                description="Aciona apenas quando a CPU permanece saturada por toda a janela configurada, ignorando picos curtos de workload.",
            ),
            _trigger(
                "I/O wait sustentado acima de {$CPU.IOWAIT.CRIT}% por {$DISK.IO.DURATION}",
                "min(/TEMPLATE/system.cpu.util[,iowait],{$DISK.IO.DURATION})>{$CPU.IOWAIT.CRIT}",
                "average",
                recovery_expression="max(/TEMPLATE/system.cpu.util[,iowait],10m)<{$CPU.IOWAIT.RECOVERY}",
                opdata="I/O wait: {ITEM.LASTVALUE1}",
                description="Indica gargalo prolongado de disco impactando a CPU.",
            ),
            _trigger(
                "Memória sustentada acima de {$MEM.UTIL.CRIT}% por {$MEM.UTIL.DURATION}",
                "min(/TEMPLATE/vm.memory.size[pused],{$MEM.UTIL.DURATION})>{$MEM.UTIL.CRIT}",
                "average",
                recovery_expression="max(/TEMPLATE/vm.memory.size[pused],10m)<{$MEM.UTIL.RECOVERY}",
                opdata="Memória: {ITEM.LASTVALUE1}",
            ),
            _trigger(
                "Uso de disco em / acima de {$DISK.UTIL.CRIT}%",
                "min(/TEMPLATE/vfs.fs.size[/,pused],15m)>{$DISK.UTIL.CRIT}",
                "high",
                recovery_expression="max(/TEMPLATE/vfs.fs.size[/,pused],15m)<{$DISK.UTIL.RECOVERY}",
                opdata="Uso /: {ITEM.LASTVALUE1}",
            ),
            _trigger(
                "Host inacessível via ICMP",
                "max(/TEMPLATE/icmpping,3m)=0",
                "disaster",
                description="O servidor parou de responder a requisições ICMP por 3 minutos consecutivos.",
            ),
            _trigger(
                "Perda elevada de pacotes ICMP (>{$ICMP.LOSS.WARN}%)",
                "min(/TEMPLATE/icmppingloss,5m)>{$ICMP.LOSS.WARN}",
                "warning",
                opdata="Perda: {ITEM.LASTVALUE1}",
            ),
        ],
        "macros": [
            _macro("{$CPU.UTIL.CRIT}", "90", "Limiar crítico de uso de CPU (%)"),
            _macro("{$CPU.UTIL.RECOVERY}", "75", "Limiar de recuperação de CPU (%) para evitar flapping"),
            _macro("{$CPU.UTIL.DURATION}", "30m", "Tempo sustentado de CPU alta antes de alertar (ajuste por host, ex.: 2h)"),
            _macro("{$CPU.IOWAIT.CRIT}", "35", "Limiar crítico de CPU iowait (%)"),
            _macro("{$CPU.IOWAIT.RECOVERY}", "20", "Limiar de recuperação de iowait (%)"),
            _macro("{$DISK.IO.DURATION}", "30m", "Tempo sustentado de I/O alto antes de alertar"),
            _macro("{$MEM.UTIL.CRIT}", "90", "Limiar crítico de memória (%)"),
            _macro("{$MEM.UTIL.RECOVERY}", "80", "Limiar de recuperação de memória (%)"),
            _macro("{$MEM.UTIL.DURATION}", "15m", "Tempo sustentado de memória alta"),
            _macro("{$DISK.UTIL.CRIT}", "85", "Limiar crítico de espaço em disco (%)"),
            _macro("{$DISK.UTIL.RECOVERY}", "80", "Limiar de recuperação de espaço em disco (%)"),
            _macro("{$ICMP.LOSS.WARN}", "20", "Percentual máximo aceitável de perda ICMP"),
        ],
    },
    {
        "id": "base-windows",
        "title": "Windows (Operação Anti-Fadiga)",
        "groups": ["Templates/Operating systems"],
        "description": "Template base Windows Server com CPU e I/O sustentados, separação de reboot inesperado (Event ID 6008/41) vs. planejado (1074) e disco/memória.",
        "items": [
            _item("CPU utilization", r'perf_counter_en["\Processor Information(_Total)\% Processor Time"]', value_type="float", units="%", description="Uso total de CPU no Windows"),
            _item("Memory utilization", r'perf_counter_en["\Memory\% Committed Bytes In Use"]', value_type="float", units="%", description="Percentual de memória comprometida"),
            _item("Disk time (% busy)", r'perf_counter_en["\PhysicalDisk(_Total)\% Disk Time"]', value_type="float", units="%", description="Percentual de tempo de disco ocupado"),
            _item("Disk queue length", r'perf_counter_en["\PhysicalDisk(_Total)\Avg. Disk Queue Length"]', value_type="float", description="Tamanho médio da fila de I/O de disco"),
            _item("Free disk space on C:", "vfs.fs.size[C:,free]", units="B", interval="5m", description="Espaço livre em C:"),
            _item("Disk usage on C:", "vfs.fs.size[C:,pused]", value_type="float", units="%", interval="5m", description="Uso percentual do volume C:"),
            _item("ICMP ping", "icmpping", type_="Simple check", description="Disponibilidade via ICMP"),
            _item("System uptime", "system.uptime", interval="5m", units="uptime", description="Tempo desde o último boot"),
            _item("Unexpected shutdown event (6008/41)", "eventlog[System,,\"Error|Critical\",,^(6008|41)$,,skip]", type_="Zabbix agent (active)", value_type="log", interval="1m", description="Registra desligamentos inesperados ou perda de energia (Kernel-Power 41 / EventLog 6008)"),
            _item("Planned reboot/shutdown event (1074)", "eventlog[System,,,,^1074$,,skip]", type_="Zabbix agent (active)", value_type="log", interval="1m", description="Registra reinicializações iniciadas por usuário ou aplicação (manutenção)"),
            _item("Windows service state (Spooler)", "service.info[spooler,state]", interval="5m", description="Estado do serviço (0=Running)"),
        ],
        "triggers": [
            _trigger(
                "CPU sustentada acima de {$CPU.UTIL.CRIT}% por {$CPU.UTIL.DURATION}",
                r'min(/TEMPLATE/perf_counter_en["\Processor Information(_Total)\% Processor Time"],{$CPU.UTIL.DURATION})>{$CPU.UTIL.CRIT}',
                "high",
                recovery_expression=r'max(/TEMPLATE/perf_counter_en["\Processor Information(_Total)\% Processor Time"],10m)<{$CPU.UTIL.RECOVERY}',
                opdata="CPU: {ITEM.LASTVALUE1}",
            ),
            _trigger(
                "I/O de disco sustentado acima de {$DISK.IO.CRIT}% por {$DISK.IO.DURATION}",
                r'min(/TEMPLATE/perf_counter_en["\PhysicalDisk(_Total)\% Disk Time"],{$DISK.IO.DURATION})>{$DISK.IO.CRIT}',
                "average",
                recovery_expression=r'max(/TEMPLATE/perf_counter_en["\PhysicalDisk(_Total)\% Disk Time"],10m)<{$DISK.IO.RECOVERY}',
                opdata="Disk Time: {ITEM.LASTVALUE1}",
            ),
            _trigger(
                "Memória sustentada acima de {$MEM.UTIL.CRIT}% por {$MEM.UTIL.DURATION}",
                r'min(/TEMPLATE/perf_counter_en["\Memory\% Committed Bytes In Use"],{$MEM.UTIL.DURATION})>{$MEM.UTIL.CRIT}',
                "average",
                recovery_expression=r'max(/TEMPLATE/perf_counter_en["\Memory\% Committed Bytes In Use"],10m)<{$MEM.UTIL.RECOVERY}',
            ),
            _trigger(
                "Disco C: acima de {$DISK.UTIL.CRIT}%",
                "min(/TEMPLATE/vfs.fs.size[C:,pused],15m)>{$DISK.UTIL.CRIT}",
                "high",
                recovery_expression="max(/TEMPLATE/vfs.fs.size[C:,pused],15m)<{$DISK.UTIL.RECOVERY}",
            ),
            _trigger(
                "Desligamento INESPERADO detectado (Event ID 6008/41)",
                'nodata(/TEMPLATE/eventlog[System,,"Error|Critical",,^(6008|41)$,,skip],30m)=0',
                "high",
                manual_close=True,
                description="O servidor sofreu desligamento não programado ou falha súbita de energia (sem intervenção limpa).",
            ),
            _trigger(
                "Reinício planejado / iniciado por usuário (Event ID 1074)",
                "nodata(/TEMPLATE/eventlog[System,,,,^1074$,,skip],15m)=0",
                "information",
                manual_close=True,
                description="Evento informativo de manutenção/reinício iniciado intencionalmente.",
            ),
            _trigger(
                "Host inacessível via ICMP",
                "max(/TEMPLATE/icmpping,3m)=0",
                "disaster",
            ),
        ],
        "macros": [
            _macro("{$CPU.UTIL.CRIT}", "90", "Limiar crítico de CPU (%)"),
            _macro("{$CPU.UTIL.RECOVERY}", "75", "Limiar de recuperação de CPU (%)"),
            _macro("{$CPU.UTIL.DURATION}", "30m", "Tempo sustentado de CPU alta"),
            _macro("{$DISK.IO.CRIT}", "85", "Limiar crítico de % Disk Time"),
            _macro("{$DISK.IO.RECOVERY}", "65", "Limiar de recuperação de % Disk Time"),
            _macro("{$DISK.IO.DURATION}", "30m", "Tempo sustentado de I/O de disco alto"),
            _macro("{$MEM.UTIL.CRIT}", "90", "Limiar crítico de memória (%)"),
            _macro("{$MEM.UTIL.RECOVERY}", "80", "Limiar de recuperação de memória (%)"),
            _macro("{$MEM.UTIL.DURATION}", "15m", "Tempo sustentado de memória alta"),
            _macro("{$DISK.UTIL.CRIT}", "85", "Limiar crítico de espaço em C: (%)"),
            _macro("{$DISK.UTIL.RECOVERY}", "80", "Limiar de recuperação de espaço em C: (%)"),
        ],
    },
    {
        "id": "base-macos",
        "title": "macOS",
        "groups": ["Templates/Operating systems"],
        "description": "Template base para macOS com CPU sustentada, memória, disco, rede e uptime.",
        "items": [
            _item("CPU utilization", "system.cpu.util", value_type="float", units="%", description="Uso total de CPU"),
            _item("Load average (1m)", "system.cpu.load[all,avg1]", value_type="float"),
            _item("Memory utilization", "vm.memory.size[pused]", value_type="float", units="%"),
            _item("Free disk space on /", "vfs.fs.size[/,free]", units="B", interval="5m"),
            _item("Disk usage on /", "vfs.fs.size[/,pused]", value_type="float", units="%", interval="5m"),
            _item("Network incoming on en0", "net.if.in[en0]", units="bps"),
            _item("Network outgoing on en0", "net.if.out[en0]", units="bps"),
            _item("ICMP ping", "icmpping", type_="Simple check"),
            _item("System uptime", "system.uptime", interval="5m", units="uptime"),
            _item("Number of processes", "proc.num[]"),
        ],
        "triggers": [
            _trigger("CPU sustentada acima de {$CPU.UTIL.CRIT}% por {$CPU.UTIL.DURATION}", "min(/TEMPLATE/system.cpu.util,{$CPU.UTIL.DURATION})>{$CPU.UTIL.CRIT}", "warning", recovery_expression="max(/TEMPLATE/system.cpu.util,10m)<{$CPU.UTIL.RECOVERY}"),
            _trigger("Memória acima de {$MEM.UTIL.CRIT}%", "min(/TEMPLATE/vm.memory.size[pused],15m)>{$MEM.UTIL.CRIT}", "average", recovery_expression="max(/TEMPLATE/vm.memory.size[pused],10m)<{$MEM.UTIL.RECOVERY}"),
            _trigger("Disco / acima de {$DISK.UTIL.CRIT}%", "min(/TEMPLATE/vfs.fs.size[/,pused],15m)>{$DISK.UTIL.CRIT}", "high", recovery_expression="max(/TEMPLATE/vfs.fs.size[/,pused],15m)<{$DISK.UTIL.RECOVERY}"),
            _trigger("Host inacessível via ICMP", "max(/TEMPLATE/icmpping,3m)=0", "disaster"),
        ],
        "macros": [
            _macro("{$CPU.UTIL.CRIT}", "90", "Limiar crítico de CPU (%)"),
            _macro("{$CPU.UTIL.RECOVERY}", "75", "Limiar de recuperação de CPU (%)"),
            _macro("{$CPU.UTIL.DURATION}", "30m", "Tempo sustentado de CPU alta"),
            _macro("{$MEM.UTIL.CRIT}", "90", "Limiar crítico de memória (%)"),
            _macro("{$MEM.UTIL.RECOVERY}", "80", "Limiar de recuperação de memória (%)"),
            _macro("{$DISK.UTIL.CRIT}", "85", "Limiar crítico de disco (%)"),
            _macro("{$DISK.UTIL.RECOVERY}", "80", "Limiar de recuperação de disco (%)"),
        ],
    },
    {
        "id": "base-bsd",
        "title": "BSD / FreeBSD",
        "groups": ["Templates/Operating systems"],
        "description": "Template base para FreeBSD e derivados (pfSense/OPNsense/TrueNAS) com CPU sustentada, memória, disco e rede.",
        "items": [
            _item("CPU utilization", "system.cpu.util", value_type="float", units="%"),
            _item("Load average (1m)", "system.cpu.load[all,avg1]", value_type="float"),
            _item("Memory utilization", "vm.memory.size[pused]", value_type="float", units="%"),
            _item("Free disk space on /", "vfs.fs.size[/,free]", units="B", interval="5m"),
            _item("Disk usage on /", "vfs.fs.size[/,pused]", value_type="float", units="%", interval="5m"),
            _item("Network incoming on em0", "net.if.in[em0]", units="bps"),
            _item("Network outgoing on em0", "net.if.out[em0]", units="bps"),
            _item("ICMP ping", "icmpping", type_="Simple check"),
            _item("System uptime", "system.uptime", interval="5m", units="uptime"),
            _item("Number of processes", "proc.num[]"),
        ],
        "triggers": [
            _trigger("CPU sustentada acima de {$CPU.UTIL.CRIT}% por {$CPU.UTIL.DURATION}", "min(/TEMPLATE/system.cpu.util,{$CPU.UTIL.DURATION})>{$CPU.UTIL.CRIT}", "warning", recovery_expression="max(/TEMPLATE/system.cpu.util,10m)<{$CPU.UTIL.RECOVERY}"),
            _trigger("Memória acima de {$MEM.UTIL.CRIT}%", "min(/TEMPLATE/vm.memory.size[pused],15m)>{$MEM.UTIL.CRIT}", "average", recovery_expression="max(/TEMPLATE/vm.memory.size[pused],10m)<{$MEM.UTIL.RECOVERY}"),
            _trigger("Disco / acima de {$DISK.UTIL.CRIT}%", "min(/TEMPLATE/vfs.fs.size[/,pused],15m)>{$DISK.UTIL.CRIT}", "high", recovery_expression="max(/TEMPLATE/vfs.fs.size[/,pused],15m)<{$DISK.UTIL.RECOVERY}"),
            _trigger("Host inacessível via ICMP", "max(/TEMPLATE/icmpping,3m)=0", "disaster"),
        ],
        "macros": [
            _macro("{$CPU.UTIL.CRIT}", "90", "Limiar crítico de CPU (%)"),
            _macro("{$CPU.UTIL.RECOVERY}", "75", "Limiar de recuperação de CPU (%)"),
            _macro("{$CPU.UTIL.DURATION}", "30m", "Tempo sustentado de CPU alta"),
            _macro("{$MEM.UTIL.CRIT}", "90", "Limiar crítico de memória (%)"),
            _macro("{$MEM.UTIL.RECOVERY}", "80", "Limiar de recuperação de memória (%)"),
            _macro("{$DISK.UTIL.CRIT}", "85", "Limiar crítico de disco (%)"),
            _macro("{$DISK.UTIL.RECOVERY}", "80", "Limiar de recuperação de disco (%)"),
        ],
    },
    {
        "id": "base-network",
        "title": "Rede / Appliance (SNMP)",
        "groups": ["Templates/Network devices"],
        "description": "Template base para switches, firewalls, UPS e appliances de rede via SNMP com OIDs padrão MIB-II.",
        "items": [
            _item("SNMP agent availability", "zabbix[host,snmp,available]", type_="Zabbix internal", interval="1m", description="Disponibilidade do agente SNMP"),
            _item("ICMP ping", "icmpping", type_="Simple check", description="Ping ICMP"),
            _item("ICMP loss", "icmppingloss", type_="Simple check", value_type="float", units="%", description="Perda de pacotes ICMP"),
            _item("System uptime (SNMP)", "system.net.uptime[sysUpTime.0]", type_="SNMP agent", snmp_oid="1.3.6.1.2.1.1.3.0", units="uptime", interval="5m", description="Uptime coletado via MIB-II"),
            _item("System description (SNMP)", "system.descr[sysDescr.0]", type_="SNMP agent", snmp_oid="1.3.6.1.2.1.1.1.0", value_type="character", interval="1h", description="Descrição do firmware/hardware"),
            _item("Interface 1 operational status", "net.if.status[ifOperStatus.1]", type_="SNMP agent", snmp_oid="1.3.6.1.2.1.2.2.1.8.1", interval="1m", description="Status operacional da interface 1 (1=up, 2=down)"),
            _item("Interface 1 incoming traffic", "net.if.in[ifHCInOctets.1]", type_="SNMP agent", snmp_oid="1.3.6.1.2.1.31.1.1.1.6.1", units="bps", description="Tráfego de entrada (64-bit counter)"),
            _item("Interface 1 outgoing traffic", "net.if.out[ifHCOutOctets.1]", type_="SNMP agent", snmp_oid="1.3.6.1.2.1.31.1.1.1.10.1", units="bps", description="Tráfego de saída (64-bit counter)"),
        ],
        "triggers": [
            _trigger("Host inacessível via ICMP", "max(/TEMPLATE/icmpping,3m)=0", "disaster"),
            _trigger("Agente SNMP indisponível por 5m", "max(/TEMPLATE/zabbix[host,snmp,available],5m)=0", "high"),
            _trigger("Interface 1 fora do ar (DOWN)", "max(/TEMPLATE/net.if.status[ifOperStatus.1],3m)=2", "high"),
        ],
        "macros": [
            _macro("{$SNMP_COMMUNITY}", "public", "Community SNMP v2c (sobrescrever por host ou usar SNMPv3)"),
        ],
    },
]


def get_base_templates() -> List[Dict[str, Any]]:
    return deepcopy(BASE_TEMPLATES)


def get_base_template(template_id: str) -> Optional[Dict[str, Any]]:
    for template in BASE_TEMPLATES:
        if template["id"] == template_id:
            return deepcopy(template)
    return None
