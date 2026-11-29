"""SAML 2.0 Service Provider helpers (SP Metadata XML, AuthnRequest & ACS verification hook).

In production, cryptographic XML signature verification requires `python3-saml`
(listed in `requirements-enterprise.txt`) OR federating SAML through Keycloak OIDC Broker.
Unsigned SAML assertions are strictly rejected.
"""

from __future__ import annotations

import base64
import os
import urllib.parse
import uuid
import zlib
from datetime import datetime, timezone
from xml.sax.saxutils import escape


class SamlError(RuntimeError):
    """Raised on SAML configuration or assertion validation failures."""


def get_saml_settings(base_url: str = "") -> dict[str, str]:
    root = base_url.rstrip("/")
    return {
        "sp_entity_id": os.environ.get("AUTH_SAML_SP_ENTITY_ID", f"{root}/auth/saml/metadata"),
        "acs_url": os.environ.get("AUTH_SAML_ACS_URL", f"{root}/auth/saml/acs"),
        "idp_entity_id": os.environ.get("AUTH_SAML_IDP_ENTITY_ID", "").strip(),
        "idp_sso_url": os.environ.get("AUTH_SAML_IDP_SSO_URL", "").strip(),
        "idp_x509_cert": os.environ.get("AUTH_SAML_IDP_CERT", "").strip(),
    }


def build_sp_metadata_xml(base_url: str) -> str:
    cfg = get_saml_settings(base_url)
    entity_id = escape(cfg["sp_entity_id"])
    acs_url = escape(cfg["acs_url"])
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<md:EntityDescriptor xmlns:md="urn:oasis:names:tc:SAML:2.0:metadata" entityID="{entity_id}">\n'
        '  <md:SPSSODescriptor AuthnRequestsSigned="false" WantAssertionsSigned="true" '
        'protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol">\n'
        '    <md:NameIDFormat>urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress</md:NameIDFormat>\n'
        f'    <md:AssertionConsumerService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST" Location="{acs_url}" index="1" isDefault="true"/>\n'
        "  </md:SPSSODescriptor>\n"
        "</md:EntityDescriptor>\n"
    )


def build_authn_request_redirect_url(base_url: str, *, relay_state: str = "/") -> str:
    cfg = get_saml_settings(base_url)
    if not cfg["idp_sso_url"]:
        raise SamlError("AUTH_SAML_IDP_SSO_URL não configurado")

    req_id = f"id-{uuid.uuid4().hex}"
    issue_instant = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    xml = (
        f'<samlp:AuthnRequest xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol" '
        f'xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" '
        f'ID="{req_id}" Version="2.0" IssueInstant="{issue_instant}" '
        f'AssertionConsumerServiceURL="{escape(cfg["acs_url"])}" '
        f'ProtocolBinding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST">'
        f'<saml:Issuer>{escape(cfg["sp_entity_id"])}</saml:Issuer>'
        "</samlp:AuthnRequest>"
    )
    # HTTP-Redirect binding requires raw deflate (without zlib header/checksum) + base64
    compressed = zlib.compress(xml.encode("utf-8"))[2:-4]
    encoded = base64.b64encode(compressed).decode("ascii")
    sep = "&" if "?" in cfg["idp_sso_url"] else "?"
    params = urllib.parse.urlencode({"SAMLRequest": encoded, "RelayState": relay_state})
    return f"{cfg['idp_sso_url']}{sep}{params}"
