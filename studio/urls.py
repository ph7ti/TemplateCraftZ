"""URL routes for TemplateCraftZ (versioned /api/v1/ + /api/ aliases + frontend)."""

from django.urls import path

from . import auth_views, views


def _api_patterns(prefix: str):
    return [
        path(f"{prefix}health", views.health),
        path(f"{prefix}auth/me", auth_views.auth_me),
        path(f"{prefix}base-templates", views.list_base_templates),
        path(f"{prefix}base-templates/<str:template_id>", views.get_base_template_detail),
        path(f"{prefix}recipes", views.list_recipes),
        path(f"{prefix}recipes/<str:recipe_id>", views.get_recipe_detail),
        path(f"{prefix}examples", views.list_recipes),
        path(f"{prefix}examples/<str:recipe_id>", views.get_recipe_detail),
        path(f"{prefix}templates", views.templates_collection),
        path(f"{prefix}templates/<str:template_id>", views.template_detail),
        path(f"{prefix}templates/<str:template_id>/clone", views.template_clone),
        path(f"{prefix}templates/<str:template_id>/catalog-meta", views.template_catalog_meta),
        path(f"{prefix}templates/<str:template_id>/revisions", views.template_revisions),
        path(f"{prefix}templates/<str:template_id>/revisions/<int:revision_number>", views.template_revision_detail),
        path(f"{prefix}templates/<str:template_id>/revisions/<int:revision_number>/restore", views.template_revision_restore),
        path(f"{prefix}templates/<str:template_id>/export", views.export_saved_template),
        path(f"{prefix}templates/<str:template_id>/export-gitops", views.export_template_gitops),
        path(f"{prefix}export", views.export_current),
        path(f"{prefix}export/diff", views.export_version_diff),
        path(f"{prefix}wizard/options", views.wizard_options_view),
        path(f"{prefix}wizard/generate", views.wizard_generate_view),
        path(f"{prefix}import", views.import_template),
        path(f"{prefix}lint", views.lint_current),
        path(f"{prefix}lint/quick-fix", views.lint_quick_fix),
        path(f"{prefix}lint/harden-all", views.lint_harden_all),
        path(f"{prefix}docs", views.docs_catalog_view),
        path(f"{prefix}blocks/catalog", views.block_catalog_view),
        path(f"{prefix}triggers/compile", views.compile_trigger_view),
        path(f"{prefix}triggers/infer", views.infer_trigger_view),
        path(f"{prefix}triggers/scenarios", views.trigger_scenarios_view),
        path(f"{prefix}triggers/simulate", views.simulate_trigger_view),
        path(f"{prefix}lld/presets", views.lld_presets_view),
        path(f"{prefix}environments", views.environments_collection),
        path(f"{prefix}environments/<int:env_id>", views.environment_detail),
        path(f"{prefix}zabbix/test-connection", views.zabbix_test_connection),
        path(f"{prefix}zabbix/dry-run", views.zabbix_dry_run),
        path(f"{prefix}zabbix/promote-check", views.zabbix_promote_check),
        path(f"{prefix}zabbix/publish", views.zabbix_publish),
        path(f"{prefix}zabbix/templates", views.zabbix_list_remote_templates),
        path(f"{prefix}zabbix/pull", views.zabbix_pull_remote_template),
        path(f"{prefix}audit", views.audit_recent),
    ]


urlpatterns = [
    path("", views.index, name="index"),
    path("login/", auth_views.login_view, name="login"),
    path("logout/", auth_views.logout_view, name="logout"),
    path("auth/oidc/login", auth_views.oidc_login, name="oidc_login"),
    path("auth/oidc/callback", auth_views.oidc_callback, name="oidc_callback"),
    path("auth/saml/metadata", auth_views.saml_metadata, name="saml_metadata"),
    path("auth/saml/login", auth_views.saml_login, name="saml_login"),
    path("auth/saml/acs", auth_views.saml_acs, name="saml_acs"),
    *_api_patterns("api/v1/"),
    *_api_patterns("api/"),
]
