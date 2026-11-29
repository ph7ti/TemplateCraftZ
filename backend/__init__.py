"""Zabbix Template Builder.

A small graphical builder for Zabbix templates.

The public API is intentionally framework-free so it can be used by the Flask
frontend, tests, or a future CLI.
"""

from .template import (
    TemplateBuilderError,
    TemplateRepository,
    build_template,
    validate_template,
)

__all__ = [
    "TemplateBuilderError",
    "TemplateRepository",
    "build_template",
    "validate_template",
]
