"""Pure Zabbix template domain package (zero web-framework dependencies)."""

from .context import AuditEvent, AuditLogger, EnvironmentProfile, Principal, RequestContext
from .ir import SCHEMA_VERSION, SUPPORTED_VERSIONS, TemplateBuilderError, normalize_template, zabbix_uuid

__all__ = [
    "AuditEvent",
    "AuditLogger",
    "EnvironmentProfile",
    "Principal",
    "RequestContext",
    "SCHEMA_VERSION",
    "SUPPORTED_VERSIONS",
    "TemplateBuilderError",
    "normalize_template",
    "zabbix_uuid",
]
