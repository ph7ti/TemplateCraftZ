"""Compatibility shim re-exporting pure domain core functions."""

from core.adapters import export_xml, export_yaml, import_xml, import_yaml
from core.ir import TemplateBuilderError, normalize_template
from core.repository import JsonFileRepository as TemplateRepository

validate_template = normalize_template
build_template = normalize_template

__all__ = [
    "TemplateBuilderError",
    "TemplateRepository",
    "build_template",
    "export_xml",
    "export_yaml",
    "import_xml",
    "import_yaml",
    "validate_template",
]
