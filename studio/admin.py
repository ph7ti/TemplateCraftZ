from django.contrib import admin

from .models import AuditLogEntry, TemplateRevision, ZabbixEnvironmentProfile, ZabbixTemplate


@admin.register(ZabbixTemplate)
class ZabbixTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "technical_name", "target_version", "revision", "updated_by", "updated_at")
    search_fields = ("name", "technical_name", "description")
    list_filter = ("target_version",)
    readonly_fields = ("id", "revision", "created_at", "updated_at")


@admin.register(TemplateRevision)
class TemplateRevisionAdmin(admin.ModelAdmin):
    list_display = ("template", "revision", "changed_by", "note", "created_at")
    list_filter = ("changed_by",)
    readonly_fields = ("template", "revision", "payload", "changed_by", "created_at")


@admin.register(AuditLogEntry)
class AuditLogEntryAdmin(admin.ModelAdmin):
    list_display = ("created_at", "action", "target_type", "target_id", "actor_username", "actor_source")
    list_filter = ("action", "actor_source")
    search_fields = ("target_id", "actor_username", "request_id")
    readonly_fields = ("action", "target_type", "target_id", "actor_username", "actor_source", "request_id", "metadata", "created_at")


@admin.register(ZabbixEnvironmentProfile)
class ZabbixEnvironmentProfileAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "base_url", "zabbix_version", "require_dry_run", "allow_direct_import")
    list_filter = ("kind", "zabbix_version")
