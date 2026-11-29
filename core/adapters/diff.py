"""Version-to-version export diff generator (Zabbix 6.0 <-> 6.4 <-> 7.0)."""

from __future__ import annotations

import difflib
from typing import Any, Dict, List

from ..ir import SUPPORTED_VERSIONS, TemplateBuilderError, normalize_template
from .xml_codec import export_xml
from .yaml_codec import export_yaml


def compare_versions_export(
    template: Dict[str, Any],
    *,
    from_version: str = "6.0",
    to_version: str = "7.0",
    fmt: str = "yaml",
) -> Dict[str, Any]:
    """Export the same canonical IR into two Zabbix versions and return a structured diff."""
    fv = str(from_version or "6.0").strip()
    tv = str(to_version or "7.0").strip()
    fmt_clean = str(fmt or "yaml").strip().lower()
    if fv not in SUPPORTED_VERSIONS or tv not in SUPPORTED_VERSIONS:
        raise TemplateBuilderError("Versões inválidas para comparação. Use 6.0, 6.4 ou 7.0", field="version")
    if fmt_clean not in {"yaml", "xml"}:
        raise TemplateBuilderError("Formato inválido. Use yaml ou xml", field="format")

    ir = normalize_template(template)
    exporter = export_yaml if fmt_clean == "yaml" else export_xml
    left_text = exporter(ir, target_version=fv)
    right_text = exporter(ir, target_version=tv)

    # Ignore timestamp line (`date:`) when computing meaningful schema diff
    left_lines = [ln for ln in left_text.splitlines() if not ln.strip().startswith(("date:", "<date>"))]
    right_lines = [ln for ln in right_text.splitlines() if not ln.strip().startswith(("date:", "<date>"))]

    diff_lines = list(
        difflib.unified_diff(
            left_lines,
            right_lines,
            fromfile=f"Zabbix {fv}.{fmt_clean}",
            tofile=f"Zabbix {tv}.{fmt_clean}",
            lineterm="",
            n=2,
        )
    )

    highlights: List[str] = []
    if fv == "6.0" and tv in {"6.4", "7.0"}:
        highlights.append("Grupos de topo migram de 'groups' (6.0) para 'template_groups' (6.4/7.0).")
    elif tv == "6.0" and fv in {"6.4", "7.0"}:
        highlights.append("Grupos de topo convertem de 'template_groups' (6.4/7.0) para 'groups' (6.0).")

    if any(i.get("timeout") and i["type"] != "HTTP agent" for i in ir["items"]):
        if "7.0" in {fv, tv} and fv != tv:
            highlights.append("Timeout por item não-HTTP é emitido apenas no Zabbix 7.0.")
    if any(r.get("enabled_lifetime") for r in ir["discovery_rules"]):
        if "7.0" in {fv, tv} and fv != tv:
            highlights.append("Campo 'enabled_lifetime' em regras LLD é suportado apenas no Zabbix 7.0.")

    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))

    return {
        "from_version": fv,
        "to_version": tv,
        "format": fmt_clean,
        "added_lines": added,
        "removed_lines": removed,
        "highlights": highlights,
        "diff_lines": diff_lines,
        "unified_diff": "\n".join(diff_lines),
    }
