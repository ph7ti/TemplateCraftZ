"""Django settings for TemplateCraftZ (Zabbix Template Builder).

Uses SQLite by default for local/lab development and is structured for seamless
PostgreSQL migration via environment variables (`DB_ENGINE=postgres`, `DB_NAME`, etc.).
"""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Auto-load local `.env` when present without overriding existing process env vars
_dotenv_path = BASE_DIR / ".env"
if _dotenv_path.exists():
    for _raw_line in _dotenv_path.read_text(encoding="utf-8").splitlines():
        _line = _raw_line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "dev-insecure-templatecraftz-change-in-staging-and-prod",
)
DEBUG = os.environ.get("DJANGO_DEBUG", "true").lower() in {"1", "true", "yes"}

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",")
    if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "studio.apps.StudioConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "studio.middleware.SecurityHeadersMiddleware",
    "studio.middleware.SimpleRateLimitMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "studio.middleware.TrustedProxyKerberosMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "frontend"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# Database: SQLite for local dev/lab, PostgreSQL ready via environment variables
if os.environ.get("DB_ENGINE", "").lower() in {"postgres", "postgresql"}:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("DB_NAME", "templatecraftz"),
            "USER": os.environ.get("DB_USER", "templatecraftz"),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "HOST": os.environ.get("DB_HOST", "127.0.0.1"),
            "PORT": os.environ.get("DB_PORT", "5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.environ.get("SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
        }
    }

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "frontend" / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# TemplateCraftZ auth mode guardrail:
# "dev_anonymous" in local lab; "enforced" in staging/production (Local / OIDC / LDAP / Kerberos / SAML)
TEMPLATECRAFTZ_AUTH_MODE = os.environ.get("TEMPLATECRAFTZ_AUTH_MODE", "dev_anonymous")
LOGIN_URL = "/login/"

# Cookie & session security hardening
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = int(os.environ.get("SESSION_COOKIE_AGE", "28800"))  # 8h
if not DEBUG:
    SESSION_COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "true").lower() in {"1", "true", "yes"}
    CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Pluggable authentication backends (Local + optional django-auth-ldap when installed & enabled)
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
if os.environ.get("AUTH_LDAP_ENABLED", "false").lower() in {"1", "true", "yes"}:
    try:
        import ldap  # type: ignore  # noqa: F401
        from django_auth_ldap.config import LDAPSearch  # type: ignore

        AUTHENTICATION_BACKENDS.insert(0, "django_auth_ldap.backend.LDAPBackend")
        AUTH_LDAP_SERVER_URI = os.environ.get("AUTH_LDAP_SERVER_URI", "")
        AUTH_LDAP_BIND_DN = os.environ.get("AUTH_LDAP_BIND_DN", "")
        AUTH_LDAP_BIND_PASSWORD = os.environ.get("AUTH_LDAP_BIND_PASSWORD", "")
        AUTH_LDAP_USER_SEARCH = LDAPSearch(
            os.environ.get("AUTH_LDAP_USER_SEARCH_BASE", "dc=example,dc=local"),
            ldap.SCOPE_SUBTREE,
            os.environ.get("AUTH_LDAP_USER_FILTER", "(uid=%(user)s)"),
        )
    except ImportError:
        pass

