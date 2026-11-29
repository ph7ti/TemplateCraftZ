"""Django REST API v1 and frontend views for TemplateCraftZ."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict

from django.conf import settings

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.adapters import compare_versions_export, export_xml, export_yaml, import_xml, import_yaml
from core.catalog import (
    generate_wizard_template,
    get_base_template,
    get_base_templates,
    get_block_catalog,
    get_doc_topic,
    get_docs_catalog,
    get_lld_preset,
    get_lld_presets,
    get_recipe,
    get_recipes,
    get_wizard_options,
)
from core.context import AuditEvent, EnvironmentProfile
from core.integrations import ZabbixApiClient, ZabbixApiError, normalize_zabbix_rpc_url, resolve_zabbix_token
from core.integrations.secrets import has_env_secret
from core.ir import SUPPORTED_VERSIONS, TemplateBuilderError, normalize_template
from core.linter import apply_all_anti_fatigue_fixes, apply_quick_fix, lint_template
from core.promotion import PROMOTION_POLICIES, evaluate_promotion_gate
from core.simulator import list_simulation_scenarios, simulate_trigger
from core.trigger_builder import compile_guided_trigger, infer_guided_meta
from .auth_context import build_request_context
from .models import ZabbixEnvironmentProfile
from .rbac import require_role
from .repository import DjangoAuditLogger, DjangoTemplateRepository

repo = DjangoTemplateRepository()
audit = DjangoAuditLogger()


def _parse_json_body(request: HttpRequest) -> Dict[str, Any]:
    if not request.body:
        return {}
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TemplateBuilderError(f"JSON inválido no corpo da requisição: {exc}", code="invalid_json") from exc
    if not isinstance(data, dict):
        raise TemplateBuilderError("Corpo da requisição deve ser um objeto JSON", code="invalid_json")
    return data


def _error_response(exc: TemplateBuilderError, status: int = 400) -> JsonResponse:
    if exc.code == "not_found":
        status = 404
    return JsonResponse({"error": str(exc), "code": exc.code, "field": exc.field}, status=status)


def _safe_filename(name: str, ext: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", (name or "template").strip()).strip("_") or "template"
    return f"{slug}.{ext}"


@ensure_csrf_cookie
@require_role("viewer", api=False)
def index(request: HttpRequest) -> HttpResponse:
    return render(request, "index.html")


@require_GET
def health(request: HttpRequest) -> JsonResponse:
    return JsonResponse(
        {
            "ok": True,
            "engine": "django",
            "supported_zabbix_versions": list(SUPPORTED_VERSIONS),
        }
    )


@require_GET
def list_base_templates(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"templates": get_base_templates()})


@require_GET
def get_base_template_detail(request: HttpRequest, template_id: str) -> JsonResponse:
    tpl = get_base_template(template_id)
    if not tpl:
        return JsonResponse({"error": "Template base não encontrado"}, status=404)
    return JsonResponse({"template": tpl})


@require_GET
def list_recipes(request: HttpRequest) -> JsonResponse:
    recipes = get_recipes()
    category = (request.GET.get("category") or "").strip().lower()
    if category:
        recipes = [r for r in recipes if r.get("category") == category]
    return JsonResponse({"recipes": recipes, "examples": recipes})


@require_GET
def get_recipe_detail(request: HttpRequest, recipe_id: str) -> JsonResponse:
    recipe = get_recipe(recipe_id)
    if not recipe:
        return JsonResponse({"error": "Receita/exemplo não encontrado"}, status=404)
    return JsonResponse({"recipe": recipe, "example": recipe})


@csrf_exempt
@require_http_methods(["GET", "POST"])
def templates_collection(request: HttpRequest) -> JsonResponse:
    if request.method == "GET":
        def _list_handler(req: HttpRequest) -> JsonResponse:
            q = (req.GET.get("q") or "").strip()
            category = (req.GET.get("category") or "").strip().lower()
            tag = (req.GET.get("tag") or "").strip()
            favorite = str(req.GET.get("favorite") or "").strip().lower() in {"1", "true", "yes"}
            status = (req.GET.get("status") or "").strip().lower()
            items = repo.list(q=q, category=category, tag=tag, favorite=favorite, status=status)
            if str(req.GET.get("include_score") or "").strip().lower() in {"1", "true", "yes"}:
                for t in items:
                    lrep = lint_template(t)
                    t["lint_score"] = lrep["score"]
                    t["lint_errors"] = lrep["counts"]["error"]
            return JsonResponse({"templates": items})

        return require_role("viewer")(_list_handler)(request)

    return _create_template_handler(request)


@csrf_exempt
@require_http_methods(["POST"])
@require_role("editor")
def template_clone(request: HttpRequest, template_id: str) -> JsonResponse:
    ctx = build_request_context(request)
    try:
        body = _parse_json_body(request)
        new_name = str(body.get("name") or "").strip()
        cloned = repo.clone(template_id, new_name=new_name, ctx=ctx)
        audit.record(
            AuditEvent(
                action="template.clone",
                target_type="template",
                target_id=cloned["id"],
                actor_username=ctx.actor.username,
                actor_source=ctx.actor.auth_source,
                request_id=ctx.request_id,
                metadata={"source_id": template_id, "name": cloned["name"]},
            )
        )
        return JsonResponse({"template": cloned}, status=201)
    except TemplateBuilderError as exc:
        return _error_response(exc)


@csrf_exempt
@require_http_methods(["PATCH", "POST"])
@require_role("editor")
def template_catalog_meta(request: HttpRequest, template_id: str) -> JsonResponse:
    ctx = build_request_context(request)
    try:
        body = _parse_json_body(request)
        updated = repo.update_catalog_meta(template_id, body, ctx=ctx)
        audit.record(
            AuditEvent(
                action="template.catalog_meta",
                target_type="template",
                target_id=template_id,
                actor_username=ctx.actor.username,
                actor_source=ctx.actor.auth_source,
                request_id=ctx.request_id,
                metadata={
                    "category": updated.get("category"),
                    "tags": updated.get("tags"),
                    "is_favorite": updated.get("is_favorite"),
                    "approval_status": updated.get("approval_status"),
                },
            )
        )
        return JsonResponse({"template": updated})
    except TemplateBuilderError as exc:
        return _error_response(exc)


@require_role("editor")
def _create_template_handler(request: HttpRequest) -> JsonResponse:
    ctx = build_request_context(request)
    try:
        raw = _parse_json_body(request)
        created = repo.create(raw, ctx=ctx)
        audit.record(
            AuditEvent(
                action="template.create",
                target_type="template",
                target_id=created["id"],
                actor_username=ctx.actor.username,
                actor_source=ctx.actor.auth_source,
                request_id=ctx.request_id,
                metadata={"name": created["name"], "version": created["version"]},
            )
        )
        return JsonResponse({"template": created}, status=201)
    except TemplateBuilderError as exc:
        return _error_response(exc)


@csrf_exempt
@require_http_methods(["GET", "PUT", "DELETE"])
def template_detail(request: HttpRequest, template_id: str) -> JsonResponse:
    if request.method == "GET":
        return _get_template_handler(request, template_id)
    return _mutate_template_handler(request, template_id)


@require_role("viewer")
def _get_template_handler(request: HttpRequest, template_id: str) -> JsonResponse:
    tpl = repo.get(template_id)
    if not tpl:
        return JsonResponse({"error": "Template não encontrado"}, status=404)
    return JsonResponse({"template": tpl})


@require_role("editor")
def _mutate_template_handler(request: HttpRequest, template_id: str) -> JsonResponse:
    ctx = build_request_context(request)
    if request.method == "PUT":
        try:
            raw = _parse_json_body(request)
            updated = repo.update(template_id, raw, ctx=ctx)
            audit.record(
                AuditEvent(
                    action="template.update",
                    target_type="template",
                    target_id=updated["id"],
                    actor_username=ctx.actor.username,
                    actor_source=ctx.actor.auth_source,
                    request_id=ctx.request_id,
                    metadata={"name": updated["name"], "revision": updated["revision"]},
                )
            )
            return JsonResponse({"template": updated})
        except TemplateBuilderError as exc:
            return _error_response(exc)

    deleted = repo.delete(template_id, ctx=ctx)
    if not deleted:
        return JsonResponse({"error": "Template não encontrado"}, status=404)
    audit.record(
        AuditEvent(
            action="template.delete",
            target_type="template",
            target_id=template_id,
            actor_username=ctx.actor.username,
            actor_source=ctx.actor.auth_source,
            request_id=ctx.request_id,
        )
    )
    return JsonResponse({"ok": True})


@require_GET
def template_revisions(request: HttpRequest, template_id: str) -> JsonResponse:
    if repo.get(template_id) is None:
        return JsonResponse({"error": "Template não encontrado"}, status=404)
    return JsonResponse({"revisions": repo.list_revisions(template_id)})


@require_GET
def template_revision_detail(request: HttpRequest, template_id: str, revision_number: int) -> JsonResponse:
    rev = repo.get_revision(template_id, revision_number)
    if rev is None:
        return JsonResponse({"error": "Revisão não encontrada"}, status=404)
    return JsonResponse({"revision": rev})


@csrf_exempt
@require_POST
@require_role("editor")
def template_revision_restore(request: HttpRequest, template_id: str, revision_number: int) -> JsonResponse:
    ctx = build_request_context(request)
    try:
        restored = repo.restore_revision(template_id, revision_number, ctx=ctx)
        audit.record(
            AuditEvent(
                action="template.restore",
                target_type="template",
                target_id=restored["id"],
                actor_username=ctx.actor.username,
                actor_source=ctx.actor.auth_source,
                request_id=ctx.request_id,
                metadata={"restored_from_revision": revision_number, "new_revision": restored["revision"]},
            )
        )
        return JsonResponse({"template": restored})
    except TemplateBuilderError as exc:
        return _error_response(exc)


@csrf_exempt
@require_POST
def export_version_diff(request: HttpRequest) -> JsonResponse:
    try:
        body = _parse_json_body(request)
        tpl = body.get("template") if isinstance(body.get("template"), dict) else body
        from_v = str(body.get("from_version") or request.GET.get("from") or "6.0")
        to_v = str(body.get("to_version") or request.GET.get("to") or "7.0")
        fmt = str(body.get("format") or request.GET.get("format") or "yaml")
        result = compare_versions_export(tpl, from_version=from_v, to_version=to_v, fmt=fmt)
        return JsonResponse(result)
    except TemplateBuilderError as exc:
        return _error_response(exc)


@require_GET
def wizard_options_view(request: HttpRequest) -> JsonResponse:
    return JsonResponse(get_wizard_options())


@csrf_exempt
@require_POST
def wizard_generate_view(request: HttpRequest) -> JsonResponse:
    try:
        body = _parse_json_body(request)
        ir = generate_wizard_template(body)
        return JsonResponse({"template": ir, "lint": lint_template(ir)})
    except TemplateBuilderError as exc:
        return _error_response(exc)


@csrf_exempt
@require_POST
def export_current(request: HttpRequest) -> HttpResponse:
    fmt = (request.GET.get("format") or "yaml").strip().lower()
    target_version = (request.GET.get("version") or "").strip() or None
    ctx = build_request_context(request)
    try:
        raw = _parse_json_body(request)
        ir = normalize_template(raw)
        if fmt == "yaml":
            content = export_yaml(ir, target_version=target_version)
            content_type = "application/x-yaml; charset=utf-8"
        elif fmt == "xml":
            content = export_xml(ir, target_version=target_version)
            content_type = "application/xml; charset=utf-8"
        else:
            return JsonResponse({"error": "Formato inválido. Use yaml ou xml"}, status=400)
    except TemplateBuilderError as exc:
        return _error_response(exc)

    audit.record(
        AuditEvent(
            action="template.export",
            target_type="template",
            target_id=ir["id"],
            actor_username=ctx.actor.username,
            actor_source=ctx.actor.auth_source,
            request_id=ctx.request_id,
            metadata={"format": fmt, "version": target_version or ir["version"]},
        )
    )

    if request.GET.get("inline") == "1":
        return JsonResponse({"format": fmt, "version": target_version or ir["version"], "content": content})

    resp = HttpResponse(content.encode("utf-8"), content_type=content_type)
    resp["Content-Disposition"] = f'attachment; filename="{_safe_filename(ir["name"], fmt)}"'
    return resp


@require_GET
def export_saved_template(request: HttpRequest, template_id: str) -> HttpResponse:
    tpl = repo.get(template_id)
    if not tpl:
        return JsonResponse({"error": "Template não encontrado"}, status=404)
    fmt = (request.GET.get("format") or "yaml").strip().lower()
    target_version = (request.GET.get("version") or "").strip() or None
    try:
        if fmt == "yaml":
            content = export_yaml(tpl, target_version=target_version)
            content_type = "application/x-yaml; charset=utf-8"
        elif fmt == "xml":
            content = export_xml(tpl, target_version=target_version)
            content_type = "application/xml; charset=utf-8"
        else:
            return JsonResponse({"error": "Formato inválido. Use yaml ou xml"}, status=400)
    except TemplateBuilderError as exc:
        return _error_response(exc)

    resp = HttpResponse(content.encode("utf-8"), content_type=content_type)
    resp["Content-Disposition"] = f'attachment; filename="{_safe_filename(tpl["name"], fmt)}"'
    return resp


@csrf_exempt
@require_POST
def import_template(request: HttpRequest) -> JsonResponse:
    """Import an official Zabbix YAML or XML template into canonical IR."""
    ctx = build_request_context(request)
    content = ""
    fmt = (request.GET.get("format") or "").strip().lower()

    try:
        if request.FILES.get("file"):
            uploaded = request.FILES["file"]
            content = uploaded.read().decode("utf-8")
            if not fmt:
                fmt = "xml" if uploaded.name.lower().endswith(".xml") else "yaml"
        else:
            body = _parse_json_body(request)
            content = str(body.get("content") or "")
            fmt = (str(body.get("format") or fmt)).strip().lower()

        if not fmt:
            fmt = "xml" if content.lstrip().startswith("<") else "yaml"

        if fmt == "yaml":
            ir, warnings = import_yaml(content)
        elif fmt == "xml":
            ir, warnings = import_xml(content)
        else:
            return JsonResponse({"error": "Formato inválido para importação. Use yaml ou xml"}, status=400)

        lint = lint_template(ir)
        audit.record(
            AuditEvent(
                action="template.import",
                target_type="template",
                target_id=ir["id"],
                actor_username=ctx.actor.username,
                actor_source=ctx.actor.auth_source,
                request_id=ctx.request_id,
                metadata={"format": fmt, "version": ir["version"], "items": len(ir["items"]), "triggers": len(ir["triggers"])},
            )
        )
        return JsonResponse({"template": ir, "warnings": warnings, "lint": lint})
    except TemplateBuilderError as exc:
        return _error_response(exc)


@csrf_exempt
@require_POST
def lint_current(request: HttpRequest) -> JsonResponse:
    try:
        raw = _parse_json_body(request)
        report = lint_template(raw)
        return JsonResponse(report)
    except TemplateBuilderError as exc:
        return _error_response(exc)


@csrf_exempt
@require_POST
def lint_quick_fix(request: HttpRequest) -> JsonResponse:
    try:
        body = _parse_json_body(request)
        tpl = body.get("template")
        fix_code = str(body.get("code") or "").strip()
        entity_id = str(body.get("entity_id") or "").strip()
        param = str(body.get("param") or "").strip()
        fixed = apply_quick_fix(tpl, fix_code=fix_code, entity_id=entity_id, param=param)
        return JsonResponse({"template": fixed, "lint": lint_template(fixed)})
    except TemplateBuilderError as exc:
        return _error_response(exc)


@csrf_exempt
@require_POST
def lint_harden_all(request: HttpRequest) -> JsonResponse:
    """Apply all safe anti-fatigue fixes across every trigger of the template in 1 click."""
    try:
        body = _parse_json_body(request)
        tpl = body.get("template") if isinstance(body.get("template"), dict) else body
        result = apply_all_anti_fatigue_fixes(tpl)
        return JsonResponse(result)
    except TemplateBuilderError as exc:
        return _error_response(exc)


@require_GET
def docs_catalog_view(request: HttpRequest) -> JsonResponse:
    version = (request.GET.get("version") or "7.0").strip()
    topic = (request.GET.get("topic") or "").strip()
    category = (request.GET.get("category") or "").strip()
    if topic:
        entry = get_doc_topic(topic, version=version)
        if not entry:
            return JsonResponse({"error": "Tópico de documentação não encontrado"}, status=404)
        return JsonResponse({"topic": entry})
    return JsonResponse({"version": version, "topics": get_docs_catalog(version, category=category)})


@require_GET
def block_catalog_view(request: HttpRequest) -> JsonResponse:
    return JsonResponse(get_block_catalog())


@csrf_exempt
@require_POST
def compile_trigger_view(request: HttpRequest) -> JsonResponse:
    try:
        body = _parse_json_body(request)
        meta = body.get("builder_meta") if isinstance(body.get("builder_meta"), dict) else body
        template_ref = str(body.get("template_ref") or "TEMPLATE").strip() or "TEMPLATE"
        compiled = compile_guided_trigger(meta, template_ref=template_ref)
        return JsonResponse(compiled)
    except TemplateBuilderError as exc:
        return _error_response(exc)


@csrf_exempt
@require_POST
def infer_trigger_view(request: HttpRequest) -> JsonResponse:
    try:
        body = _parse_json_body(request)
        meta = infer_guided_meta(body)
        return JsonResponse({"builder_meta": meta})
    except TemplateBuilderError as exc:
        return _error_response(exc)


@require_GET
def trigger_scenarios_view(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"scenarios": list_simulation_scenarios()})


@csrf_exempt
@require_POST
def simulate_trigger_view(request: HttpRequest) -> JsonResponse:
    try:
        body = _parse_json_body(request)
        trigger = body.get("trigger") if isinstance(body.get("trigger"), dict) else None
        macros = body.get("macros") if isinstance(body.get("macros"), list) else []
        if trigger is None and isinstance(body.get("template"), dict):
            tpl = body["template"]
            macros = tpl.get("macros") or macros
            triggers = tpl.get("triggers") or []
            trigger_id = str(body.get("trigger_id") or "").strip()
            trigger = next((t for t in triggers if t.get("id") == trigger_id or t.get("uuid") == trigger_id), None)
            if trigger is None and triggers:
                trigger = triggers[0]
        if trigger is None:
            raise TemplateBuilderError("Selecione uma trigger para simular.", field="trigger")
        scenario_id = str(body.get("scenario_id") or "short_spike").strip()
        custom_params = body.get("custom_params") if isinstance(body.get("custom_params"), dict) else None
        macro_overrides = body.get("macro_overrides") if isinstance(body.get("macro_overrides"), dict) else None
        result = simulate_trigger(
            trigger,
            macros=macros,
            scenario_id=scenario_id,
            custom_params=custom_params,
            macro_overrides=macro_overrides,
        )
        return JsonResponse(result)
    except TemplateBuilderError as exc:
        return _error_response(exc)


@require_GET
@require_role("admin")
def audit_recent(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"events": audit.recent(limit=50)})


@require_GET
def lld_presets_view(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"presets": get_lld_presets()})


def _serialize_env_profile(obj: ZabbixEnvironmentProfile) -> Dict[str, Any]:
    return {
        "id": obj.id,
        "name": obj.name,
        "kind": obj.kind,
        "base_url": obj.base_url,
        "zabbix_version": obj.zabbix_version,
        "secret_env_var": obj.secret_env_var,
        "has_env_token": has_env_secret(obj.secret_env_var),
        "require_dry_run": obj.require_dry_run,
        "allow_direct_import": obj.allow_direct_import,
        "verify_tls": obj.verify_tls,
    }


def _resolve_zabbix_target(body: Dict[str, Any]) -> tuple[EnvironmentProfile, str]:
    """Resolve either a saved ZabbixEnvironmentProfile or an ad-hoc lab URL + session token."""
    profile_id = body.get("profile_id") or body.get("environment_id")
    session_token = str(body.get("token") or "").strip()

    if profile_id:
        try:
            obj = ZabbixEnvironmentProfile.objects.get(pk=profile_id)
        except ZabbixEnvironmentProfile.DoesNotExist as exc:
            raise TemplateBuilderError("Perfil de ambiente Zabbix não encontrado", field="profile_id", code="not_found") from exc
        profile = EnvironmentProfile(
            name=obj.name,
            kind=obj.kind,
            base_url=obj.base_url,
            zabbix_version=obj.zabbix_version,
            require_dry_run=obj.require_dry_run,
            allow_direct_import=obj.allow_direct_import,
            verify_tls=obj.verify_tls,
        )
        token = resolve_zabbix_token(secret_env_var=obj.secret_env_var, session_token=session_token)
        return profile, token

    base_url = str(body.get("base_url") or "").strip()
    if not base_url:
        raise TemplateBuilderError("Informe um perfil salvo ou a URL do servidor Zabbix", field="base_url")
    normalize_zabbix_rpc_url(base_url)
    profile = EnvironmentProfile(
        name="Ad-hoc Lab",
        kind="lab",
        base_url=base_url,
        zabbix_version=str(body.get("zabbix_version") or "7.0").strip(),
        require_dry_run=True,
        allow_direct_import=True,
        verify_tls=bool(body.get("verify_tls", True)),
    )
    return profile, session_token


def _make_zabbix_client(profile: EnvironmentProfile, token: str) -> ZabbixApiClient:
    return ZabbixApiClient(profile.base_url, token=token, verify_tls=profile.verify_tls)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def environments_collection(request: HttpRequest) -> JsonResponse:
    if request.method == "GET":
        return require_role("viewer")(
            lambda req: JsonResponse({"environments": [_serialize_env_profile(e) for e in ZabbixEnvironmentProfile.objects.all()]})
        )(request)

    return _save_environment_handler(request)


@require_role("admin")
def _save_environment_handler(request: HttpRequest) -> JsonResponse:
    ctx = build_request_context(request)
    try:
        body = _parse_json_body(request)
        name = str(body.get("name") or "").strip()
        base_url = str(body.get("base_url") or "").strip()
        kind = str(body.get("kind") or "lab").strip().lower()
        if not name:
            raise TemplateBuilderError("Nome do perfil de ambiente é obrigatório", field="name")
        if kind not in {"lab", "homolog", "prod"}:
            raise TemplateBuilderError("Tipo de ambiente inválido. Use lab, homolog ou prod", field="kind")
        normalize_zabbix_rpc_url(base_url)

        obj, created = ZabbixEnvironmentProfile.objects.update_or_create(
            name=name,
            defaults={
                "kind": kind,
                "base_url": base_url,
                "zabbix_version": str(body.get("zabbix_version") or "7.0").strip(),
                "secret_env_var": str(body.get("secret_env_var") or "").strip(),
                "require_dry_run": bool(body.get("require_dry_run", True)),
                "allow_direct_import": bool(body.get("allow_direct_import", kind == "lab")),
                "verify_tls": bool(body.get("verify_tls", True)),
            },
        )
        audit.record(
            AuditEvent(
                action="environment.save",
                target_type="environment",
                target_id=str(obj.id),
                actor_username=ctx.actor.username,
                actor_source=ctx.actor.auth_source,
                request_id=ctx.request_id,
                metadata={"name": obj.name, "kind": obj.kind, "base_url": obj.base_url},
            )
        )
        return JsonResponse({"environment": _serialize_env_profile(obj)}, status=201 if created else 200)
    except (TemplateBuilderError, ZabbixApiError) as exc:
        if isinstance(exc, TemplateBuilderError):
            return _error_response(exc)
        return JsonResponse({"error": str(exc), "code": "zabbix_api_error"}, status=400)


@csrf_exempt
@require_http_methods(["DELETE"])
@require_role("admin")
def environment_detail(request: HttpRequest, env_id: int) -> JsonResponse:
    deleted, _ = ZabbixEnvironmentProfile.objects.filter(pk=env_id).delete()
    if not deleted:
        return JsonResponse({"error": "Perfil de ambiente não encontrado"}, status=404)
    return JsonResponse({"ok": True})


@csrf_exempt
@require_POST
@require_role("editor")
def zabbix_test_connection(request: HttpRequest) -> JsonResponse:
    try:
        body = _parse_json_body(request)
        profile, token = _resolve_zabbix_target(body)
        client = _make_zabbix_client(profile, token)
        result = client.test_connection()
        result["profile"] = profile.name
        result["kind"] = profile.kind
        return JsonResponse(result)
    except TemplateBuilderError as exc:
        return _error_response(exc)
    except ZabbixApiError as exc:
        return JsonResponse({"error": str(exc), "code": "zabbix_api_error", "rpc_code": exc.code}, status=502)


@csrf_exempt
@require_POST
@require_role("editor")
def zabbix_dry_run(request: HttpRequest) -> JsonResponse:
    """Export template for the target Zabbix version and validate via `configuration.importcompare`."""
    ctx = build_request_context(request)
    try:
        body = _parse_json_body(request)
        raw_tpl = body.get("template")
        if not isinstance(raw_tpl, dict):
            raise TemplateBuilderError("Campo 'template' é obrigatório para o dry-run", field="template")
        fmt = str(body.get("format") or "yaml").strip().lower()
        if fmt not in {"yaml", "xml"}:
            raise TemplateBuilderError("Formato inválido. Use yaml ou xml", field="format")

        profile, token = _resolve_zabbix_target(body)
        client = _make_zabbix_client(profile, token)
        export_ver = client.target_export_version()
        ir = normalize_template(raw_tpl)
        source = export_yaml(ir, target_version=export_ver) if fmt == "yaml" else export_xml(ir, target_version=export_ver)
        result = client.dry_run_import(source, fmt=fmt)

        audit.record(
            AuditEvent(
                action="zabbix.dry_run",
                target_type="template",
                target_id=ir["id"],
                actor_username=ctx.actor.username,
                actor_source=ctx.actor.auth_source,
                request_id=ctx.request_id,
                metadata={"profile": profile.name, "kind": profile.kind, "zabbix_version": result["zabbix_version"]},
            )
        )
        return JsonResponse(result)
    except TemplateBuilderError as exc:
        return _error_response(exc)
    except ZabbixApiError as exc:
        return JsonResponse({"error": str(exc), "code": "zabbix_api_error", "rpc_code": exc.code}, status=502)


def _sync_uuids_from_remote_template(ir: Dict[str, Any], client: ZabbixApiClient, remote_entry: Dict[str, Any]) -> Dict[str, Any]:
    """Reconcile template, item, trigger and LLD UUIDs with an existing remote Zabbix template for clean overwrite."""
    if remote_entry.get("uuid"):
        remote_uuid = str(remote_entry["uuid"]).strip().lower()
        ir["id"] = remote_uuid
        ir["uuid"] = remote_uuid
    try:
        remote_yaml = client.export_template(remote_entry["templateid"], fmt="yaml")
        remote_ir, _ = import_yaml(remote_yaml)
    except (ZabbixApiError, TemplateBuilderError):
        return ir

    item_uuids = {i["key_"]: i["uuid"] for i in remote_ir.get("items", []) if i.get("uuid")}
    trig_uuids = {t["name"]: t["uuid"] for t in remote_ir.get("triggers", []) if t.get("uuid")}
    lld_by_key = {r["key_"]: r for r in remote_ir.get("discovery_rules", [])}

    for item in ir.get("items", []):
        if item["key_"] in item_uuids:
            item["id"] = item["uuid"] = item_uuids[item["key_"]]
    for trig in ir.get("triggers", []):
        if trig["name"] in trig_uuids:
            trig["id"] = trig["uuid"] = trig_uuids[trig["name"]]
    for rule in ir.get("discovery_rules", []):
        remote_rule = lld_by_key.get(rule["key_"])
        if remote_rule:
            if remote_rule.get("uuid"):
                rule["id"] = rule["uuid"] = remote_rule["uuid"]
            ip_map = {ip["key_"]: ip["uuid"] for ip in remote_rule.get("item_prototypes", []) if ip.get("uuid")}
            tp_map = {tp["name"]: tp["uuid"] for tp in remote_rule.get("trigger_prototypes", []) if tp.get("uuid")}
            for ip in rule.get("item_prototypes", []):
                if ip["key_"] in ip_map:
                    ip["id"] = ip["uuid"] = ip_map[ip["key_"]]
            for tp in rule.get("trigger_prototypes", []):
                if tp["name"] in tp_map:
                    tp["id"] = tp["uuid"] = tp_map[tp["name"]]
    return ir


def _clone_ir_with_fresh_uuids(ir: Dict[str, Any], new_name: str) -> Dict[str, Any]:
    """Produce a copy of canonical IR with fresh RFC-4122 UUIDv4s and a versioned name."""
    from copy import deepcopy
    from core.ir import zabbix_uuid

    cloned = deepcopy(ir)
    old_tech = cloned.get("template") or cloned["name"]
    new_tpl_uuid = zabbix_uuid()
    cloned["id"] = new_tpl_uuid
    cloned["uuid"] = new_tpl_uuid
    cloned["name"] = new_name
    cloned["template"] = new_name

    def _rewire(expr: str) -> str:
        if not expr or not old_tech:
            return expr
        return expr.replace(f"/{old_tech}/", f"/{new_name}/")

    for item in cloned.get("items", []):
        u = zabbix_uuid()
        item["id"] = item["uuid"] = u
    for trig in cloned.get("triggers", []):
        u = zabbix_uuid()
        trig["id"] = trig["uuid"] = u
        trig["expression"] = _rewire(trig.get("expression", ""))
        trig["recovery_expression"] = _rewire(trig.get("recovery_expression", ""))
    for rule in cloned.get("discovery_rules", []):
        u = zabbix_uuid()
        rule["id"] = rule["uuid"] = u
        for ip in rule.get("item_prototypes", []):
            iu = zabbix_uuid()
            ip["id"] = ip["uuid"] = iu
        for tp in rule.get("trigger_prototypes", []):
            tu = zabbix_uuid()
            tp["id"] = tp["uuid"] = tu
            tp["expression"] = _rewire(tp.get("expression", ""))
            tp["recovery_expression"] = _rewire(tp.get("recovery_expression", ""))

    return normalize_template(cloned)


@csrf_exempt
@require_POST
@require_role("viewer")
def zabbix_promote_check(request: HttpRequest) -> JsonResponse:
    """Evaluate environment promotion Quality Gate (lab/homolog/prod) + optional live dry-run."""
    ctx = build_request_context(request)
    try:
        body = _parse_json_body(request)
        raw_tpl = body.get("template")
        if not isinstance(raw_tpl, dict):
            raise TemplateBuilderError("Campo 'template' é obrigatório", field="template")

        target_kind = str(body.get("target_kind") or "homolog").strip().lower()
        change_note = str(body.get("change_note") or "").strip()
        dry_run_ok = body.get("dry_run_ok")
        dry_run_detail: Dict[str, Any] = {}

        if body.get("profile_id") or body.get("environment_id") or body.get("base_url"):
            profile, token = _resolve_zabbix_target(body)
            target_kind = profile.kind
            if body.get("run_dry_run") and token:
                client = _make_zabbix_client(profile, token)
                export_ver = client.target_export_version()
                ir = normalize_template(raw_tpl)
                source = export_yaml(ir, target_version=export_ver)
                dry_diff = client.dry_run_import(source, fmt="yaml")
                dry_run_ok = True
                dry_run_detail = {
                    "server_version": client.get_version(),
                    "export_version": export_ver,
                    "diff": dry_diff,
                }

        gate = evaluate_promotion_gate(
            raw_tpl,
            target_kind=target_kind,
            dry_run_ok=dry_run_ok if isinstance(dry_run_ok, bool) else None,
            change_note=change_note,
            actor_roles=list(ctx.actor.roles),
            auth_enforced=(getattr(settings, "AUTH_MODE", "dev_anonymous") == "enforced"),
        )
        gate["policies"] = list(PROMOTION_POLICIES.values())
        if dry_run_detail:
            gate["dry_run"] = dry_run_detail
        return JsonResponse(gate)
    except TemplateBuilderError as exc:
        return _error_response(exc)
    except ZabbixApiError as exc:
        return JsonResponse({"error": str(exc), "zabbix_code": exc.code, "zabbix_data": exc.data}, status=502)


@csrf_exempt
@require_POST
@require_role("editor")
def zabbix_publish(request: HttpRequest) -> JsonResponse:
    """Export/publish a template directly to Zabbix supporting modes: create | overwrite | versioned."""
    ctx = build_request_context(request)
    try:
        body = _parse_json_body(request)
        if not body.get("confirm"):
            raise TemplateBuilderError("Confirmação explícita (confirm=true) é obrigatória para exportar ao Zabbix", field="confirm")
        raw_tpl = body.get("template")
        if not isinstance(raw_tpl, dict):
            raise TemplateBuilderError("Campo 'template' é obrigatório", field="template")
        fmt = str(body.get("format") or "yaml").strip().lower()
        if fmt not in {"yaml", "xml"}:
            raise TemplateBuilderError("Formato inválido. Use yaml ou xml", field="format")

        publish_mode = str(body.get("publish_mode") or "overwrite").strip().lower()
        if publish_mode not in {"create", "overwrite", "versioned"}:
            raise TemplateBuilderError("publish_mode inválido. Use create, overwrite ou versioned", field="publish_mode")

        profile, token = _resolve_zabbix_target(body)
        if not profile.can_import(ctx.actor):
            return JsonResponse(
                {
                    "error": f"Publicação direta bloqueada pela política do ambiente '{profile.name}' ({profile.kind}).",
                    "code": "policy_denied",
                },
                status=403,
            )

        change_note = str(body.get("change_note") or "").strip()
        if body.get("enforce_quality_gate"):
            gate = evaluate_promotion_gate(
                raw_tpl,
                target_kind=profile.kind,
                dry_run_ok=bool(body.get("dry_run_ok", True)),
                change_note=change_note,
                actor_roles=list(ctx.actor.roles),
                auth_enforced=(getattr(settings, "AUTH_MODE", "dev_anonymous") == "enforced"),
            )
            if not gate["allowed"]:
                return JsonResponse(
                    {
                        "error": f"Promoção para {profile.kind} bloqueada pelo Quality Gate ({gate['blocking_count']} pendência(s)).",
                        "code": "quality_gate_failed",
                        "gate": gate,
                    },
                    status=422,
                )

        client = _make_zabbix_client(profile, token)
        export_ver = client.target_export_version()
        ir = normalize_template(raw_tpl)

        # Handle create / overwrite / versioned modes
        published_name = ir["template"]
        if publish_mode == "create":
            existing = client.find_templates_by_host(ir["template"])
            if existing:
                return JsonResponse(
                    {
                        "error": f"Já existe um template '{ir['template']}' no Zabbix (ID {existing[0]['templateid']}). Escolha 'Sobrescrever' ou 'Versionar'.",
                        "code": "already_exists",
                        "existing_templateid": existing[0]["templateid"],
                    },
                    status=409,
                )
        elif publish_mode == "overwrite":
            existing = client.find_templates_by_host(ir["template"])
            if existing:
                ir = _sync_uuids_from_remote_template(ir, client, existing[0])
        elif publish_mode == "versioned":
            base_name = re.sub(r"\s+v\d+$", "", ir["template"]).strip()
            custom_tag = str(body.get("version_tag") or "").strip()
            if custom_tag:
                candidate = f"{base_name} {custom_tag}"
            else:
                ver_num = 2
                candidate = f"{base_name} v{ver_num}"
                while client.find_templates_by_host(candidate):
                    ver_num += 1
                    candidate = f"{base_name} v{ver_num}"
            ir = _clone_ir_with_fresh_uuids(ir, candidate)
            published_name = candidate

        source = export_yaml(ir, target_version=export_ver) if fmt == "yaml" else export_xml(ir, target_version=export_ver)

        # Always run importcompare first if required by policy (audit + fail-fast)
        dry_diff = {}
        if profile.require_dry_run:
            dry_res = client.dry_run_import(source, fmt=fmt)
            dry_diff = dry_res.get("diff", {})

        res = client.apply_import(source, fmt=fmt, delete_missing=bool(body.get("delete_missing", False)))
        audit.record(
            AuditEvent(
                action="zabbix.publish",
                target_type="template",
                target_id=ir["id"],
                actor_username=ctx.actor.username,
                actor_source=ctx.actor.auth_source,
                request_id=ctx.request_id,
                metadata={
                    "profile": profile.name,
                    "kind": profile.kind,
                    "publish_mode": publish_mode,
                    "published_name": published_name,
                    "zabbix_version": res["zabbix_version"],
                    "dry_run_checked": profile.require_dry_run,
                },
            )
        )
        res["dry_run_diff"] = dry_diff
        res["publish_mode"] = publish_mode
        res["published_name"] = published_name
        return JsonResponse(res)
    except TemplateBuilderError as exc:
        return _error_response(exc)
    except ZabbixApiError as exc:
        return JsonResponse({"error": str(exc), "code": "zabbix_api_error", "rpc_code": exc.code}, status=502)


@csrf_exempt
@require_POST
@require_role("viewer")
def zabbix_list_remote_templates(request: HttpRequest) -> JsonResponse:
    """List templates from a connected Zabbix server so users can pull & customize them."""
    try:
        body = _parse_json_body(request)
        profile, token = _resolve_zabbix_target(body)
        client = _make_zabbix_client(profile, token)
        search = str(body.get("search") or "").strip()
        limit = min(100, max(1, int(body.get("limit") or 40)))
        templates = client.list_templates(search=search, limit=limit)
        return JsonResponse({"templates": templates, "profile": profile.name})
    except TemplateBuilderError as exc:
        return _error_response(exc)
    except ZabbixApiError as exc:
        return JsonResponse({"error": str(exc), "code": "zabbix_api_error", "rpc_code": exc.code}, status=502)


@csrf_exempt
@require_POST
@require_role("editor")
def zabbix_pull_remote_template(request: HttpRequest) -> JsonResponse:
    """Pull a template directly from Zabbix (`configuration.export`) and import into canonical IR."""
    ctx = build_request_context(request)
    try:
        body = _parse_json_body(request)
        template_id = str(body.get("templateid") or "").strip()
        if not template_id:
            raise TemplateBuilderError("Campo 'templateid' é obrigatório", field="templateid")
        clone_suffix = bool(body.get("clone_as_custom", True))

        profile, token = _resolve_zabbix_target(body)
        client = _make_zabbix_client(profile, token)
        raw_yaml = client.export_template(template_id, fmt="yaml")
        ir, warnings = import_yaml(raw_yaml)
        if clone_suffix:
            from core.ir import zabbix_uuid

            new_uuid = zabbix_uuid()
            ir["id"] = new_uuid
            ir["uuid"] = new_uuid
            ir["name"] = f"{ir['name']} (Custom)"
            ir["template"] = f"{ir['template']} (Custom)"

        lint = lint_template(ir)
        audit.record(
            AuditEvent(
                action="zabbix.pull",
                target_type="template",
                target_id=ir["id"],
                actor_username=ctx.actor.username,
                actor_source=ctx.actor.auth_source,
                request_id=ctx.request_id,
                metadata={"profile": profile.name, "remote_templateid": template_id, "name": ir["name"]},
            )
        )
        return JsonResponse({"template": ir, "warnings": warnings, "lint": lint})
    except TemplateBuilderError as exc:
        return _error_response(exc)
    except ZabbixApiError as exc:
        return JsonResponse({"error": str(exc), "code": "zabbix_api_error", "rpc_code": exc.code}, status=502)


@csrf_exempt
@require_POST
@require_role("editor")
def export_template_gitops(request: HttpRequest, template_id: str) -> JsonResponse:
    """Write a deterministic YAML export into `gitops_templates/` for Git-based promotion workflows."""
    ctx = build_request_context(request)
    tpl = repo.get(template_id)
    if not tpl:
        return JsonResponse({"error": "Template não encontrado"}, status=404)
    target_version = (request.GET.get("version") or "").strip() or tpl.get("version", "7.0")
    try:
        content = export_yaml(tpl, target_version=target_version)
    except TemplateBuilderError as exc:
        return _error_response(exc)

    gitops_dir = Path(settings.BASE_DIR) / "gitops_templates"
    gitops_dir.mkdir(parents=True, exist_ok=True)
    filename = _safe_filename(tpl["name"], "yaml")
    out_path = gitops_dir / filename
    out_path.write_text(content, encoding="utf-8")

    audit.record(
        AuditEvent(
            action="template.export_gitops",
            target_type="template",
            target_id=tpl["id"],
            actor_username=ctx.actor.username,
            actor_source=ctx.actor.auth_source,
            request_id=ctx.request_id,
            metadata={"file": str(out_path.relative_to(settings.BASE_DIR)), "version": target_version},
        )
    )
    return JsonResponse({"ok": True, "path": str(out_path.relative_to(settings.BASE_DIR)), "version": target_version})
