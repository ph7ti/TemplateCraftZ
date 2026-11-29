"""End-to-end Django REST API v1 tests (ORM persistence, revisions, import/export, lint, audit)."""

import json

import pytest

from studio.models import AuditLogEntry, TemplateRevision, ZabbixTemplate


@pytest.mark.django_db
def test_health_and_catalog_endpoints(client):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["engine"] == "django"
    assert set(body["supported_zabbix_versions"]) == {"6.0", "6.4", "7.0"}

    bases = client.get("/api/v1/base-templates").json()["templates"]
    assert len(bases) >= 5

    recipes = client.get("/api/v1/recipes").json()["recipes"]
    assert any(r["id"] == "disk-io-sustained" for r in recipes)
    assert any(r["id"] == "windows-unexpected-reboot" for r in recipes)
    assert any(r["id"] == "http-api-jsonpath" for r in recipes)


@pytest.mark.django_db
def test_template_crud_revisions_and_audit_trail(client):
    payload = {
        "name": "Template Proxmox Lab",
        "description": "Teste inicial no Django",
        "version": "7.0",
        "groups": ["Templates/Lab"],
        "items": [
            {"name": "CPU util", "key_": "system.cpu.util", "value_type": "float", "units": "%", "interval": "1m"}
        ],
        "triggers": [
            {
                "name": "CPU sustentada",
                "expression": "min(/TEMPLATE/system.cpu.util,{$CPU.DUR})>{$CPU.CRIT}",
                "recovery_mode": "recovery_expression",
                "recovery_expression": "max(/TEMPLATE/system.cpu.util,10m)<75",
                "priority": "high",
            }
        ],
        "macros": [
            {"macro": "{$CPU.CRIT}", "value": "90"},
            {"macro": "{$CPU.DUR}", "value": "30m"},
        ],
    }

    create_res = client.post("/api/v1/templates", data=json.dumps(payload), content_type="application/json")
    assert create_res.status_code == 201
    created = create_res.json()["template"]
    tid = created["id"]
    assert created["revision"] == 1
    assert ZabbixTemplate.objects.filter(pk=tid).exists()

    # Update creates revision 2
    created["description"] = "Atualizado com janela de 2h"
    created["macros"][1]["value"] = "2h"
    upd_res = client.put(f"/api/v1/templates/{tid}", data=json.dumps(created), content_type="application/json")
    assert upd_res.status_code == 200
    assert upd_res.json()["template"]["revision"] == 2
    assert TemplateRevision.objects.filter(template_id=tid).count() == 2

    revs_res = client.get(f"/api/v1/templates/{tid}/revisions")
    assert revs_res.status_code == 200
    assert len(revs_res.json()["revisions"]) == 2

    # Export YAML 6.0 and 7.0
    exp60 = client.get(f"/api/v1/templates/{tid}/export?format=yaml&version=6.0")
    assert exp60.status_code == 200
    text60 = exp60.content.decode("utf-8")
    assert "groups:" in text60
    assert "template_groups:" not in text60

    exp70 = client.get(f"/api/v1/templates/{tid}/export?format=yaml&version=7.0")
    assert exp70.status_code == 200
    text70 = exp70.content.decode("utf-8")
    assert "template_groups:" in text70

    # Import back exported YAML
    imp_res = client.post("/api/v1/import", data=json.dumps({"content": text70}), content_type="application/json")
    assert imp_res.status_code == 200
    imp_data = imp_res.json()
    assert imp_data["template"]["name"] == "Template Proxmox Lab"
    assert imp_data["lint"]["ok"] is True

    # Audit log recorded actions
    actions = set(AuditLogEntry.objects.values_list("action", flat=True))
    assert {"template.create", "template.update", "template.import"} <= actions

    # Delete
    del_res = client.delete(f"/api/v1/templates/{tid}")
    assert del_res.status_code == 200
    assert not ZabbixTemplate.objects.filter(pk=tid).exists()


@pytest.mark.django_db
def test_index_page_serves_frontend_and_csrf_cookie(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "TemplateCraftZ" in res.content.decode("utf-8")
    assert "csrftoken" in res.cookies
