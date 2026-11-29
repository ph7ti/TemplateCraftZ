"""Multi-version Zabbix JSON-RPC client (6.0 LTS, 6.4 and 7.0 LTS).

Handles authentication differences automatically:
- Zabbix 6.4 and 7.0+: `Authorization: Bearer <token>` HTTP header (no `auth` body field).
- Zabbix 6.0 LTS: `"auth": "<token>"` inside JSON-RPC payload.

Primary safety feature:
- `dry_run_import()` calls `configuration.importcompare`, letting the real Zabbix server
  validate every UUID, key, trigger expression, preprocessing step and LLD rule and
  return the exact diff WITHOUT modifying anything in Zabbix.
"""

from __future__ import annotations

import ipaddress
import json
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Optional

_BLOCKED_METADATA_HOSTS = {"169.254.169.254", "169.254.170.2", "metadata.google.internal", "fd00:ec2::254"}

DEFAULT_IMPORT_RULES: Dict[str, Dict[str, bool]] = {
    "template_groups": {"createMissing": True, "updateExisting": True},
    "templates": {"createMissing": True, "updateExisting": True},
    "items": {"createMissing": True, "updateExisting": True, "deleteMissing": False},
    "triggers": {"createMissing": True, "updateExisting": True, "deleteMissing": False},
    "discoveryRules": {"createMissing": True, "updateExisting": True, "deleteMissing": False},
    "valueMaps": {"createMissing": True, "updateExisting": True, "deleteMissing": False},
}

DEFAULT_IMPORT_RULES_60: Dict[str, Dict[str, bool]] = {
    "groups": {"createMissing": True, "updateExisting": True},
    "templates": {"createMissing": True, "updateExisting": True},
    "items": {"createMissing": True, "updateExisting": True, "deleteMissing": False},
    "triggers": {"createMissing": True, "updateExisting": True, "deleteMissing": False},
    "discoveryRules": {"createMissing": True, "updateExisting": True, "deleteMissing": False},
    "valueMaps": {"createMissing": True, "updateExisting": True, "deleteMissing": False},
}


class ZabbixApiError(RuntimeError):
    """Raised on transport, authentication or Zabbix JSON-RPC validation errors."""

    def __init__(self, message: str, *, code: int = 0, data: str = ""):
        super().__init__(message)
        self.code = code
        self.data = data


def normalize_zabbix_rpc_url(base_url: str) -> str:
    """Validate (including anti-SSRF checks) and normalize a Zabbix server URL to `api_jsonrpc.php`."""
    raw = str(base_url or "").strip()
    if not raw:
        raise ZabbixApiError("URL do servidor Zabbix é obrigatória")
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ZabbixApiError("URL do Zabbix inválida. Use http:// ou https:// com hostname/IP válido.")

    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ZabbixApiError("Hostname do servidor Zabbix inválido.")

    # Anti-SSRF: block cloud metadata endpoints (while still allowing RFC1918 lab/Proxmox IPs)
    if host in _BLOCKED_METADATA_HOSTS:
        raise ZabbixApiError(f"Host bloqueado por política anti-SSRF: {host}")
    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.is_link_local or ip_obj.is_multicast:
            raise ZabbixApiError(f"Endereço IP bloqueado por política anti-SSRF: {host}")
    except ValueError:
        pass

    # Optional strict host allowlist for staging/production
    allowlist_raw = os.environ.get("ZABBIX_ALLOWED_HOSTS", "").strip()
    if allowlist_raw:
        allowed = {h.strip().lower() for h in allowlist_raw.split(",") if h.strip()}
        if host not in allowed:
            raise ZabbixApiError(
                f"Host '{host}' não está na allowlist ZABBIX_ALLOWED_HOSTS configurada pelo administrador."
            )

    if parsed.path.endswith("api_jsonrpc.php"):
        return raw
    return raw.rstrip("/") + "/api_jsonrpc.php"


def _major_minor(version_str: str) -> str:
    parts = str(version_str or "").strip().split(".")
    if len(parts) >= 2:
        return f"{parts[0]}.{parts[1]}"
    return "7.0"


class ZabbixApiClient:
    """Lightweight, testable Zabbix JSON-RPC client supporting 6.0, 6.4 and 7.0."""

    def __init__(
        self,
        base_url: str,
        *,
        token: str = "",
        verify_tls: bool = True,
        timeout: int = 15,
        transport: Optional[Callable[[str, Dict[str, Any], Dict[str, str]], Dict[str, Any]]] = None,
    ):
        self.rpc_url = normalize_zabbix_rpc_url(base_url)
        self.token = str(token or "").strip()
        self.verify_tls = bool(verify_tls)
        self.timeout = int(timeout)
        self._transport = transport
        self._req_id = 0
        self._detected_version: Optional[str] = None

    def _next_id(self) -> int:
        self._req_id += 1
        return self._req_id

    def _send(self, payload: Dict[str, Any], headers: Dict[str, str]) -> Dict[str, Any]:
        if self._transport is not None:
            return self._transport(self.rpc_url, payload, headers)

        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.rpc_url, data=body, headers=headers, method="POST")
        ctx = None
        if self.rpc_url.startswith("https://"):
            ctx = ssl.create_default_context()
            if not self.verify_tls:
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=ctx) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise ZabbixApiError(f"Erro HTTP {exc.code} ao contatar Zabbix", code=exc.code, data=detail) from exc
        except urllib.error.URLError as exc:
            raise ZabbixApiError(f"Não foi possível conectar ao Zabbix ({self.rpc_url}): {exc.reason}") from exc

        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ZabbixApiError(f"Resposta não-JSON retornada por {self.rpc_url}") from exc

    def call(self, method: str, params: Any, *, authenticated: bool = True) -> Any:
        headers = {"Content-Type": "application/json-rpc"}
        payload: Dict[str, Any] = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
            "id": self._next_id(),
        }

        if authenticated:
            if not self.token:
                raise ZabbixApiError("API Token do Zabbix é obrigatório para esta operação")
            ver = self._detected_version or self.get_version()
            if _major_minor(ver) == "6.0":
                payload["auth"] = self.token
            else:
                headers["Authorization"] = f"Bearer {self.token}"

        response = self._send(payload, headers)
        if "error" in response:
            err = response["error"]
            msg = str(err.get("message") or "Erro na API do Zabbix")
            data = str(err.get("data") or "")
            full = f"{msg}: {data}" if data else msg
            raise ZabbixApiError(full, code=int(err.get("code") or 0), data=data)
        return response.get("result")

    def get_version(self) -> str:
        version = str(self.call("apiinfo.version", [], authenticated=False) or "").strip()
        self._detected_version = version
        return version

    def target_export_version(self) -> str:
        ver = self._detected_version or self.get_version()
        mm = _major_minor(ver)
        return mm if mm in {"6.0", "6.4", "7.0"} else "7.0"

    def test_connection(self) -> Dict[str, Any]:
        version = self.get_version()
        authenticated_ok = False
        templates_sample = 0
        if self.token:
            res = self.call("template.get", {"output": ["templateid", "name"], "limit": 1}, authenticated=True)
            authenticated_ok = isinstance(res, list)
            templates_sample = len(res) if isinstance(res, list) else 0
        return {
            "ok": True,
            "rpc_url": self.rpc_url,
            "version": version,
            "export_version": self.target_export_version(),
            "authenticated": authenticated_ok,
            "templates_visible": templates_sample,
        }

    def _rules_for_version(self, *, delete_missing: bool = False) -> Dict[str, Dict[str, bool]]:
        base = DEFAULT_IMPORT_RULES_60 if self.target_export_version() == "6.0" else DEFAULT_IMPORT_RULES
        rules = {k: dict(v) for k, v in base.items()}
        if delete_missing:
            for key in ("items", "triggers", "discoveryRules"):
                rules[key]["deleteMissing"] = True
        return rules

    def dry_run_import(self, source: str, *, fmt: str = "yaml") -> Dict[str, Any]:
        """Run `configuration.importcompare` on the Zabbix server (zero writes)."""
        version = self._detected_version or self.get_version()
        diff = self.call(
            "configuration.importcompare",
            {
                "format": fmt.lower(),
                "rules": self._rules_for_version(delete_missing=False),
                "source": source,
            },
            authenticated=True,
        )
        return {
            "ok": True,
            "zabbix_version": version,
            "export_version": self.target_export_version(),
            "format": fmt.lower(),
            "diff": diff if isinstance(diff, dict) else {},
        }

    def apply_import(self, source: str, *, fmt: str = "yaml", delete_missing: bool = False) -> Dict[str, Any]:
        """Execute `configuration.import` to create/update the template on the target Zabbix."""
        version = self._detected_version or self.get_version()
        result = self.call(
            "configuration.import",
            {
                "format": fmt.lower(),
                "rules": self._rules_for_version(delete_missing=delete_missing),
                "source": source,
            },
            authenticated=True,
        )
        return {
            "ok": bool(result),
            "zabbix_version": version,
            "export_version": self.target_export_version(),
            "format": fmt.lower(),
        }

    def list_templates(self, *, search: str = "", limit: int = 40) -> list[Dict[str, Any]]:
        """List templates available on the Zabbix server for live pull/customization."""
        params: Dict[str, Any] = {
            "output": ["templateid", "host", "name", "description"],
            "sortfield": "name",
            "limit": int(limit),
        }
        if search.strip():
            params["search"] = {"name": search.strip()}
        res = self.call("template.get", params, authenticated=True)
        return res if isinstance(res, list) else []

    def find_templates_by_host(self, host_name: str) -> list[Dict[str, Any]]:
        """Exact lookup of templates matching technical `host` name (including UUID for overwrite sync)."""
        res = self.call(
            "template.get",
            {"output": ["templateid", "host", "name", "uuid"], "filter": {"host": [host_name]}},
            authenticated=True,
        )
        return res if isinstance(res, list) else []

    def export_template(self, template_id: str, *, fmt: str = "yaml") -> str:
        """Pull an existing template from Zabbix via `configuration.export`."""
        tid = str(template_id or "").strip()
        if not tid:
            raise ZabbixApiError("templateid é obrigatório para exportar do Zabbix")
        res = self.call(
            "configuration.export",
            {"format": fmt.lower(), "options": {"templates": [tid]}},
            authenticated=True,
        )
        if not isinstance(res, str) or not res.strip():
            raise ZabbixApiError("Zabbix retornou exportação vazia para o template solicitado")
        return res
