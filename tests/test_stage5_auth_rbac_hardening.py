"""Stage 5 tests: Pluggable Auth (Local, OIDC/Keycloak, Kerberos proxy, SAML), RBAC, SSRF & Security Headers."""

import json

import pytest
from django.contrib.auth.models import Group, User

from core.integrations import ZabbixApiError, normalize_zabbix_rpc_url
from studio.auth_providers.oidc import build_authorization_url, exchange_code_for_userinfo, generate_pkce_pair
from studio.auth_providers.registry import sync_user_roles_from_groups
from studio.auth_providers.saml import build_authn_request_redirect_url, build_sp_metadata_xml


def test_ssrf_guard_blocks_metadata_and_enforces_allowlist(monkeypatch):
    # RFC1918 lab/Proxmox IPs remain allowed by default
    assert normalize_zabbix_rpc_url("http://192.168.10.20/zabbix") == "http://192.168.10.20/zabbix/api_jsonrpc.php"

    # Cloud metadata / link-local always blocked
    for bad in ("http://169.254.169.254/latest", "http://metadata.google.internal", "http://169.254.1.5"):
        with pytest.raises(ZabbixApiError):
            normalize_zabbix_rpc_url(bad)

    # Strict allowlist blocks unlisted hosts
    monkeypatch.setenv("ZABBIX_ALLOWED_HOSTS", "192.168.10.20,zabbix-hml.empresa.local")
    assert normalize_zabbix_rpc_url("https://zabbix-hml.empresa.local") == "https://zabbix-hml.empresa.local/api_jsonrpc.php"
    with pytest.raises(ZabbixApiError):
        normalize_zabbix_rpc_url("http://10.99.99.99/zabbix")


@pytest.mark.django_db
def test_enforced_auth_and_rbac_roles(client, settings):
    settings.TEMPLATECRAFTZ_AUTH_MODE = "enforced"

    # Unauthenticated API call -> 401; HTML page -> redirect to /login/
    assert client.get("/api/v1/templates").status_code == 401
    index_res = client.get("/")
    assert index_res.status_code == 302
    assert "/login/" in index_res["Location"]

    # Create Viewer user and log in via /login/
    viewer = User.objects.create_user(username="ana_viewer", password="secret-password-123")
    sync_user_roles_from_groups(viewer, ["tcz-viewer"])
    login_res = client.post("/login/", {"username": "ana_viewer", "password": "secret-password-123"})
    assert login_res.status_code == 302

    # Viewer can read templates, cannot create templates (403), cannot view audit log (403)
    assert client.get("/api/v1/templates").status_code == 200
    assert client.post("/api/v1/templates", data=json.dumps({"name": "X"}), content_type="application/json").status_code == 403
    assert client.get("/api/v1/audit").status_code == 403

    # Promote to Editor -> can create templates, still cannot save environment profiles (admin-only)
    sync_user_roles_from_groups(viewer, ["monitoring-team"])
    create_res = client.post(
        "/api/v1/templates",
        data=json.dumps({"name": "Editor Template", "items": [{"name": "CPU", "key_": "system.cpu.util"}]}),
        content_type="application/json",
    )
    assert create_res.status_code == 201
    env_res = client.post(
        "/api/v1/environments",
        data=json.dumps({"name": "Lab", "kind": "lab", "base_url": "http://192.168.1.50/zabbix"}),
        content_type="application/json",
    )
    assert env_res.status_code == 403

    # Promote to Admin -> can manage environments & read audit log
    sync_user_roles_from_groups(viewer, ["zabbix-admins"])
    assert client.get("/api/v1/audit").status_code == 200
    env_ok = client.post(
        "/api/v1/environments",
        data=json.dumps({"name": "Lab Admin", "kind": "lab", "base_url": "http://192.168.1.50/zabbix"}),
        content_type="application/json",
    )
    assert env_ok.status_code == 201


@pytest.mark.django_db
def test_kerberos_trusted_proxy_auth_only_trusts_allowlisted_ip(client, settings, monkeypatch):
    settings.TEMPLATECRAFTZ_AUTH_MODE = "enforced"
    monkeypatch.setenv("AUTH_KERBEROS_ENABLED", "true")
    monkeypatch.setenv("AUTH_TRUSTED_PROXY_IPS", "10.0.0.10")

    # Untrusted IP trying to spoof REMOTE_USER is rejected (401)
    res_spoof = client.get("/api/v1/templates", REMOTE_ADDR="192.168.99.99", HTTP_REMOTE_USER="carlos@CORP.LOCAL")
    assert res_spoof.status_code == 401

    # Trusted reverse proxy IP succeeds and normalizes user + sets auth_source=kerberos
    res_ok = client.get("/api/v1/templates", REMOTE_ADDR="10.0.0.10", HTTP_REMOTE_USER="carlos@CORP.LOCAL")
    assert res_ok.status_code == 200
    me = client.get("/api/v1/auth/me").json()
    assert me["user"]["username"] == "carlos"
    assert me["user"]["auth_source"] == "kerberos"


@pytest.mark.django_db
def test_oidc_keycloak_pkce_flow_and_saml_metadata(client, monkeypatch):
    verifier, challenge = generate_pkce_pair()
    assert len(verifier) >= 43 and len(challenge) >= 43

    discovery = {
        "authorization_endpoint": "https://kc.local/realms/mon/protocol/openid-connect/auth",
        "token_endpoint": "https://kc.local/realms/mon/protocol/openid-connect/token",
        "userinfo_endpoint": "https://kc.local/realms/mon/protocol/openid-connect/userinfo",
    }
    auth_url = build_authorization_url(
        discovery,
        client_id="templatecraftz",
        redirect_uri="https://tcz.local/auth/oidc/callback",
        state="st123",
        code_challenge=challenge,
    )
    assert "code_challenge_method=S256" in auth_url
    assert "state=st123" in auth_url

    def fake_http(url, *, data=None, headers=None):
        if "token" in url:
            return {"access_token": "tok-kc"}
        return {
            "preferred_username": "maria.noc",
            "email": "maria@empresa.local",
            "realm_access": {"roles": ["tcz-publisher"]},
        }

    info = exchange_code_for_userinfo(
        discovery,
        code="abc",
        client_id="templatecraftz",
        client_secret="sec",
        redirect_uri="https://tcz.local/auth/oidc/callback",
        code_verifier=verifier,
        http_json=fake_http,
    )
    assert info["username"] == "maria.noc"
    assert "tcz-publisher" in info["groups"]

    # SAML SP metadata + AuthnRequest URL
    monkeypatch.setenv("AUTH_SAML_ENABLED", "true")
    monkeypatch.setenv("AUTH_SAML_IDP_SSO_URL", "https://idp.empresa.local/sso/saml")
    meta_res = client.get("/auth/saml/metadata")
    assert meta_res.status_code == 200
    assert "EntityDescriptor" in meta_res.content.decode("utf-8")
    redirect_url = build_authn_request_redirect_url("https://tcz.local")
    assert "SAMLRequest=" in redirect_url


@pytest.mark.django_db
def test_security_headers_and_dynamic_wizard_options(client):
    res = client.get("/api/v1/wizard/options")
    assert res.status_code == 200
    assert res["X-Content-Type-Options"] == "nosniff"
    assert "Content-Security-Policy" in res

    assets = {a["id"]: a for a in res.json()["assets"]}
    linux_mods = {m["id"] for m in assets["linux"]["modules"]}
    win_mods = {m["id"] for m in assets["windows"]["modules"]}
    snmp_mods = {m["id"] for m in assets["snmp_device"]["modules"]}
    http_mods = {m["id"] for m in assets["http_api"]["modules"]}

    # Modules must be strictly relevant to each asset type!
    assert "systemd_lld" in linux_mods and "windows_services_lld" not in linux_mods
    assert "windows_services_lld" in win_mods and "systemd_lld" not in win_mods
    assert "snmp_interfaces_lld" in snmp_mods and "cpu" not in snmp_mods
    assert "tls" in http_mods and "disk_io" not in http_mods
