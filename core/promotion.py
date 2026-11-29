"""Environment Promotion Quality Gate (Lab -> Homologacao -> Producao).

Pure domain rules that block risky templates from being promoted to Homologation or
Production unless anti-fatigue score, structural validation, dry-run importcompare
and change justification requirements are satisfied.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .ir import TemplateBuilderError, normalize_template
from .linter import lint_template

PROMOTION_POLICIES: Dict[str, Dict[str, Any]] = {
    "lab": {
        "kind": "lab",
        "label": "Lab (Proxmox / Local)",
        "min_score": 0,
        "max_errors": 0,
        "require_dry_run": False,
        "require_change_note": False,
        "required_roles": ["editor", "publisher", "admin"],
        "description": "Exige apenas validação estrutural limpa (0 erros críticos). Ideal para prototipagem e estresse.",
    },
    "homolog": {
        "kind": "homolog",
        "label": "Homologação (Staging)",
        "min_score": 75,
        "max_errors": 0,
        "require_dry_run": True,
        "require_change_note": False,
        "required_roles": ["publisher", "admin"],
        "description": "Exige 0 erros críticos, nota Anti-Fadiga >= 75 e validação prévia via importcompare (dry-run).",
    },
    "prod": {
        "kind": "prod",
        "label": "Produção",
        "min_score": 85,
        "max_errors": 0,
        "require_dry_run": True,
        "require_change_note": True,
        "required_roles": ["publisher", "admin"],
        "description": "Exige 0 erros críticos, nota Anti-Fadiga >= 85, importcompare aprovado, justificativa/ticket e papel publisher/admin.",
    },
}


def get_promotion_policy(target_kind: str) -> Dict[str, Any]:
    kind = str(target_kind or "lab").strip().lower()
    if kind not in PROMOTION_POLICIES:
        raise TemplateBuilderError(f"Ambiente alvo desconhecido: {target_kind}", field="target_kind")
    return dict(PROMOTION_POLICIES[kind])


def evaluate_promotion_gate(
    template: Dict[str, Any],
    *,
    target_kind: str = "homolog",
    dry_run_ok: Optional[bool] = None,
    change_note: str = "",
    actor_roles: Optional[List[str]] = None,
    auth_enforced: bool = False,
) -> Dict[str, Any]:
    """Evaluate all promotion quality gates for a template targeting lab/homolog/prod."""
    policy = get_promotion_policy(target_kind)
    ir = normalize_template(template)
    lint = lint_template(ir)

    checks: List[Dict[str, Any]] = []

    # 1. Structural errors check
    err_count = int(lint["counts"]["error"])
    checks.append({
        "id": "zero_errors",
        "label": "Validação estrutural e referências sem erros críticos",
        "passed": err_count <= policy["max_errors"],
        "required": True,
        "detail": "0 erros críticos encontrados." if err_count == 0 else f"{err_count} erro(s) crítico(s) impedem a promoção.",
    })

    # 2. Minimum entities sanity check
    has_entities = bool(ir.get("items") or ir.get("discovery_rules"))
    checks.append({
        "id": "has_monitoring",
        "label": "Template possui pelo menos 1 métrica ou regra LLD",
        "passed": has_entities,
        "required": True,
        "detail": (
            f"{len(ir.get('items', []))} item(ns), {len(ir.get('triggers', []))} trigger(s), "
            f"{len(ir.get('discovery_rules', []))} LLD(s)."
            if has_entities
            else "Adicione pelo menos 1 item ou descoberta LLD antes de promover."
        ),
    })

    # 3. Anti-fatigue score floor
    score = int(lint["score"])
    min_score = int(policy["min_score"])
    score_ok = score >= min_score
    checks.append({
        "id": "anti_fatigue_score",
        "label": f"Nota Anti-Fadiga mínima ({min_score}/100)",
        "passed": score_ok,
        "required": True,
        "detail": (
            f"Nota atual {score}/100 atende ao piso de {policy['label']}."
            if score_ok
            else f"Nota atual {score}/100 está abaixo do piso {min_score}/100. Use 'Aplicar Pacote Anti-Fadiga' em 1 clique."
        ),
    })

    # 4. Dry-run importcompare requirement
    if policy["require_dry_run"]:
        dr_passed = dry_run_ok is True
        checks.append({
            "id": "dry_run_importcompare",
            "label": "Validação ao vivo via Zabbix importcompare (Dry-Run)",
            "passed": dr_passed,
            "required": True,
            "detail": (
                "Dry-run importcompare aprovado no servidor alvo."
                if dr_passed
                else "Execute o Dry-Run (importcompare) contra o servidor alvo antes de promover."
            ),
        })

    # 5. Change justification / ticket for Prod
    if policy["require_change_note"]:
        note_ok = len(str(change_note or "").strip()) >= 8
        checks.append({
            "id": "change_note",
            "label": "Justificativa / Ticket de Mudança registrado",
            "passed": note_ok,
            "required": True,
            "detail": (
                f"Justificativa informada: '{str(change_note).strip()[:80]}'"
                if note_ok
                else "Informe motivo ou número do chamado/RFC (mínimo 8 caracteres) para trilha de auditoria."
            ),
        })

    # 6. RBAC role check when auth is enforced
    if auth_enforced:
        roles = set(actor_roles or [])
        allowed_roles = set(policy["required_roles"])
        role_ok = bool(roles & allowed_roles)
        checks.append({
            "id": "rbac_role",
            "label": f"Permissão RBAC ({' / '.join(policy['required_roles'])})",
            "passed": role_ok,
            "required": True,
            "detail": (
                f"Usuário autorizado com papéis: {', '.join(sorted(roles))}."
                if role_ok
                else f"Requer um dos papéis: {', '.join(policy['required_roles'])}."
            ),
        })

    blocking = [c for c in checks if c["required"] and not c["passed"]]
    return {
        "allowed": len(blocking) == 0,
        "target_kind": policy["kind"],
        "policy": policy,
        "lint": lint,
        "checks": checks,
        "blocking_count": len(blocking),
    }
