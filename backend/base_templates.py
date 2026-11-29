"""Compatibility shim re-exporting base templates from core.catalog."""

from core.catalog.base_templates import BASE_TEMPLATES, get_base_template, get_base_templates

__all__ = ["BASE_TEMPLATES", "get_base_template", "get_base_templates"]
