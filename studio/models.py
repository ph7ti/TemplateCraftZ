"""Django ORM models for templates, revisions, audit log and Zabbix environments."""

from __future__ import annotations

from django.db import models


class ZabbixTemplate(models.Model):
    """Canonical template persisted in SQLite (lab) or PostgreSQL (staging/prod)."""

    CATEGORY_CHOICES = [
        ("linux", "Linux / Unix"),
        ("windows", "Windows Server"),
        ("network", "Rede / SNMP / UPS"),
        ("web", "Web / API / SaaS"),
        ("database", "Banco de Dados"),
        ("custom", "Customizado / Outros"),
    ]
    STATUS_CHOICES = [
        ("draft", "Rascunho"),
        ("validated", "Validado (Lab)"),
        ("approved", "Homologado (Equipe)"),
    ]

    id = models.CharField(max_length=32, primary_key=True)
    name = models.CharField(max_length=255)
    technical_name = models.CharField(max_length=255, db_index=True)
    description = models.TextField(blank=True, default="")
    target_version = models.CharField(max_length=10, default="7.0")
    schema_version = models.PositiveIntegerField(default=1)
    revision = models.PositiveIntegerField(default=1)
    category = models.CharField(max_length=32, choices=CATEGORY_CHOICES, default="custom", db_index=True)
    tags = models.JSONField(default=list, blank=True)
    is_favorite = models.BooleanField(default=False, db_index=True)
    approval_status = models.CharField(max_length=24, choices=STATUS_CHOICES, default="draft", db_index=True)
    payload = models.JSONField(default=dict)
    created_by = models.CharField(max_length=150, default="local-dev")
    updated_by = models.CharField(max_length=150, default="local-dev")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "Zabbix Template"
        verbose_name_plural = "Zabbix Templates"

    def __str__(self) -> str:
        return f"{self.name} (v{self.target_version} · rev {self.revision})"


class TemplateRevision(models.Model):
    """Immutable snapshot of every template revision for rollback and audit."""

    template = models.ForeignKey(ZabbixTemplate, on_delete=models.CASCADE, related_name="revisions")
    revision = models.PositiveIntegerField()
    payload = models.JSONField(default=dict)
    changed_by = models.CharField(max_length=150, default="local-dev")
    note = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-revision"]
        unique_together = ("template", "revision")
        verbose_name = "Template Revision"
        verbose_name_plural = "Template Revisions"

    def __str__(self) -> str:
        return f"{self.template.name} @ rev {self.revision}"


class AuditLogEntry(models.Model):
    """Append-only audit trail for template edits, imports, exports and Zabbix pushes."""

    action = models.CharField(max_length=64, db_index=True)
    target_type = models.CharField(max_length=64)
    target_id = models.CharField(max_length=64, blank=True, default="", db_index=True)
    actor_username = models.CharField(max_length=150, db_index=True)
    actor_source = models.CharField(max_length=64, default="local-dev")
    request_id = models.CharField(max_length=64, blank=True, default="")
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Audit Log Entry"
        verbose_name_plural = "Audit Log Entries"

    def __str__(self) -> str:
        return f"[{self.action}] {self.target_type}:{self.target_id} by {self.actor_username}"


class ZabbixEnvironmentProfile(models.Model):
    """Registered Zabbix servers (Lab Proxmox, Homolog, Prod) — never stores plaintext tokens."""

    ENV_KINDS = [
        ("lab", "Lab (Proxmox / Local)"),
        ("homolog", "Homologação"),
        ("prod", "Produção"),
    ]

    name = models.CharField(max_length=120, unique=True)
    kind = models.CharField(max_length=16, choices=ENV_KINDS, default="lab")
    base_url = models.URLField(max_length=512)
    zabbix_version = models.CharField(max_length=10, default="7.0")
    secret_env_var = models.CharField(
        max_length=120,
        blank=True,
        default="",
        help_text="Nome da variável de ambiente ou referência de cofre contendo o API Token (nunca salvar token puro).",
    )
    require_dry_run = models.BooleanField(default=True)
    allow_direct_import = models.BooleanField(default=False)
    verify_tls = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["kind", "name"]
        verbose_name = "Zabbix Environment Profile"
        verbose_name_plural = "Zabbix Environment Profiles"

    def __str__(self) -> str:
        return f"{self.name} ({self.get_kind_display()} · Zabbix {self.zabbix_version})"
