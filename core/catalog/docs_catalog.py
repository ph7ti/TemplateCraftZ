"""Contextual Zabbix official documentation catalog (6.0 LTS, 6.4 and 7.0 LTS).

Every entry explains the concept in plain Portuguese for non-specialists, gives a
practical operational example, and builds an exact link to the official Zabbix manual
for the currently selected version.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional

from ..ir import SUPPORTED_VERSIONS

_DOCS_ENTRIES: List[Dict[str, Any]] = [
    {
        "id": "sustained_duration",
        "category": "anti-fadiga",
        "title": "Duração sustentada (evitar alertas em picos de workload)",
        "summary": "Em vez de alertar no primeiro pico de CPU ou I/O, use min() ou percentile() com uma janela de tempo parametrizada por macro (ex.: 30m ou 2h).",
        "when_to_use": "Use para CPU, I/O de disco, memória e tráfego de rede onde picos curtos fazem parte do trabalho normal do servidor.",
        "example": "min(/Template/system.cpu.util,{$CPU.UTIL.DURATION})>{$CPU.UTIL.CRIT}",
        "tip": "Com a duração em uma macro ({$CPU.UTIL.DURATION}), um servidor de ETL pode usar 2h enquanto um servidor web usa 15m — usando o mesmo template!",
        "path": "appendix/functions/aggregate",
    },
    {
        "id": "hysteresis",
        "category": "anti-fadiga",
        "title": "Histerese (Expressão de Recuperação / Anti-Flapping)",
        "summary": "Define um limiar mais baixo para fechar o alerta do que o limiar usado para abrir (ex.: abre > 90%, só fecha < 75% por 10m).",
        "when_to_use": "Sempre que uma métrica oscila perto do limite (CPU em 89% ↔ 91%), evitando dezenas de alertas abre/fecha.",
        "example": "Problema: min(/T/system.cpu.util,30m)>90 | Recuperação: max(/T/system.cpu.util,10m)<75",
        "tip": "Ative recovery_mode = recovery_expression. Uma folga de 10% a 15% elimina a maior parte do flapping.",
        "path": "config/triggers/expression#hysteresis",
    },
    {
        "id": "maintenance_window",
        "category": "anti-fadiga",
        "title": "Excluir janela de backup / batch na trigger",
        "summary": "Usa as funções time() e dayofweek() para impedir acionamentos durante janelas conhecidas de carga pesada.",
        "when_to_use": "Quando um servidor executa backups, rotinas noturnas ou fechamento contábil em horário previsível.",
        "example": "min(/T/system.cpu.util,30m)>90 and (time()<010000 or time()>050000)",
        "tip": "O formato de time() no Zabbix é HHMMSS (ex.: 01:00 = 010000, 05:00 = 050000).",
        "path": "appendix/functions/time",
    },
    {
        "id": "unexpected_reboot",
        "category": "anti-fadiga",
        "title": "Reboot inesperado vs. manutenção planejada",
        "summary": "No Windows, Event ID 6008 e Kernel-Power 41 indicam queda abrupta (sem intervenção humana), enquanto Event ID 1074 indica reinício solicitado por usuário/processo.",
        "when_to_use": "Para parar de acordar o plantão em reinícios de manutenção, mantendo alerta crítico em quedas reais ou falhas de energia.",
        "example": 'eventlog[System,,"Error|Critical",,^(6008|41)$,,skip]',
        "tip": "Ative 'Permitir fechamento manual' (manual_close) em alertas de evento pontual para que o analista encerre após validar.",
        "path": "config/items/itemtypes/zabbix_agent/win_keys",
    },
    {
        "id": "trigger_functions",
        "category": "triggers",
        "title": "Funções de Trigger (min, avg, max, percentile, nodata, change)",
        "summary": "min() exige que TODOS os pontos no período ultrapassem o limite; avg() usa a média; percentile(...,95) tolera 5% de picos isolados; nodata() detecta ausência de coleta ou presença recente de log.",
        "when_to_use": "Prefira min() ou percentile() para recursos voláteis; evite last() em CPU/I/O.",
        "example": "percentile(/T/system.cpu.util,1h,95)>{$CPU.UTIL.CRIT}",
        "tip": "Para 'abaixo de X por todo o período' (ex.: espaço livre), use max() < limiar — pois se o máximo ficou abaixo, todos ficaram abaixo.",
        "path": "appendix/functions",
    },
    {
        "id": "zabbix_agent",
        "category": "itens",
        "title": "Zabbix Agent (Passivo vs. Ativo)",
        "summary": "No modo Passivo, o Zabbix Server consulta o agente; no modo Ativo, o agente envia os dados (obrigatório para log[] e eventlog[]).",
        "when_to_use": "Use Ativo para logs, Event Viewer do Windows e hosts atrás de NAT/firewall.",
        "example": "system.cpu.util | vfs.fs.size[/,pused] | eventlog[System,,,,^1074$,,skip]",
        "tip": "Mantenha history em 30d e trends em 365d para economizar espaço no banco do Zabbix.",
        "path": "config/items/itemtypes/zabbix_agent",
    },
    {
        "id": "http_agent",
        "category": "nao-tradicional",
        "title": "HTTP Agent + Dependent Items + JSONPath",
        "summary": "Permite monitorar APIs REST, microserviços, SaaS, câmeras e appliances modernos sem instalar agente no host.",
        "when_to_use": "Sempre que um ativo expõe um endpoint HTTP/HTTPS retornando JSON, XML ou texto.",
        "example": "Master HTTP GET {$API.URL} -> Dependentes com preprocessing JSONPATH $.status e $.latency_ms",
        "tip": "Faça 1 única chamada HTTP no item master e crie vários Itens Dependentes (intervalo 0) para extrair cada campo — evita sobrecarregar a API.",
        "path": "config/items/itemtypes/http",
    },
    {
        "id": "snmp_agent",
        "category": "nao-tradicional",
        "title": "SNMP Agent (Nobreaks/UPS, Switches, Sensores)",
        "summary": "Coleta métricas de equipamentos de rede, energia e climatização usando OIDs SNMP.",
        "when_to_use": "Para switches, firewalls, UPS/nobreaks, impressoras, storages e sensores ambientais.",
        "example": "OID 1.3.6.1.2.1.33.1.2.7.0 (temperatura UPS) + preprocessing MULTIPLIER 0.1",
        "tip": "No Zabbix 6.4+ e 7.0, prefira walk[OID] em um item master + itens dependentes para reduzir drasticamente requisições SNMP.",
        "path": "config/items/itemtypes/snmp",
    },
    {
        "id": "preprocessing",
        "category": "itens",
        "title": "Preprocessing (JSONPath, Regex, Multiplicador, Taxa/s)",
        "summary": "Transforma o dado bruto coletado antes de gravar no banco do Zabbix.",
        "when_to_use": "Extrair campos JSON/XML, converter contadores acumulados em taxa/segundo (CHANGE_PER_SECOND), ajustar casas decimais (MULTIPLIER 0.1) ou descartar repetições.",
        "example": "JSONPATH: $.data.temperature -> MULTIPLIER: 0.1 -> DISCARD_UNCHANGED_HEARTBEAT: 10m",
        "tip": "DISCARD_UNCHANGED_HEARTBEAT reduz muito o tamanho do banco para status que raramente mudam.",
        "path": "config/items/preprocessing",
    },
    {
        "id": "user_macros",
        "category": "boas-praticas",
        "title": "Macros de Usuário ({$MACRO}) e Macros com Contexto",
        "summary": "Variáveis declaradas no template com valor padrão que podem ser sobrescritas por host no Zabbix sem duplicar o template.",
        "when_to_use": "Em TODOS os limiares, janelas de duração, URLs, portas, OIDs e filtros regex.",
        "example": '{$CPU.UTIL.DURATION} = 30m (no template) -> sobrescrito para 2h apenas no host de ETL.',
        "tip": "Para segredos (tokens de API, senhas), use tipo 'secret' (SECRET_TEXT) para nunca expor o valor no YAML exportado.",
        "path": "config/macros/user_macros",
    },
    {
        "id": "lld_overview",
        "category": "lld",
        "title": "Low-Level Discovery (LLD)",
        "summary": "Descobre automaticamente discos, interfaces de rede, serviços ou filas e cria itens/triggers a partir de protótipos.",
        "when_to_use": "Quando cada host tem nomes ou quantidades diferentes de discos, partições, NICs ou serviços.",
        "example": "vfs.dev.discovery + filtro {#DEVNAME} NOT_MATCHES_REGEX ^(loop|ram|dm-)\\d*$",
        "tip": "Sempre filtre dispositivos virtuais (loop, ram, docker, lo) no filtro LLD para evitar dezenas de itens inúteis.",
        "path": "discovery/low_level_discovery",
    },
]


def _normalize_version(version: Optional[str]) -> str:
    v = str(version or "7.0").strip()
    return v if v in SUPPORTED_VERSIONS else "7.0"


def get_docs_catalog(version: Optional[str] = "7.0", *, category: str = "") -> List[Dict[str, Any]]:
    ver = _normalize_version(version)
    cat = category.strip().lower()
    items: List[Dict[str, Any]] = []
    for entry in _DOCS_ENTRIES:
        if cat and entry["category"] != cat:
            continue
        copy = deepcopy(entry)
        copy["version"] = ver
        copy["url"] = f"https://www.zabbix.com/documentation/{ver}/en/manual/{entry['path']}"
        items.append(copy)
    return items


def get_doc_topic(topic_id: str, version: Optional[str] = "7.0") -> Optional[Dict[str, Any]]:
    for entry in get_docs_catalog(version):
        if entry["id"] == topic_id:
            return entry
    return None
