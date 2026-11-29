/**
 * Stage 8 Beta Usability Modals:
 *   1. Shared Team Template Catalog (search, categories, tags, favorites, status & 1-click clone)
 *   2. Environment Promotion Flow (Lab -> Homologacao -> Producao) with Quality Gate & 1-click Anti-Fatigue hardening
 */

import { api, escapeHtml } from "./api.js";
import { pushHistorySnapshot, state } from "./state.js";

let _deps = {};
let _promoProfiles = [];
let _promoDryRunPassedFor = null; // `${profileId}:${templateRevKey}`
let _promoSelectedKind = "homolog";

const CATEGORY_LABELS = {
  linux: "Linux / Unix",
  windows: "Windows",
  network: "Rede / SNMP",
  web: "Web / API",
  database: "Banco de Dados",
  custom: "Custom",
};

const STATUS_LABELS = {
  draft: "Rascunho",
  validated: "Validado (Lab)",
  approved: "Homologado",
};

// =========================================================================
// 1. SHARED TEAM CATALOG
// =========================================================================

async function refreshCatalogList() {
  const listEl = document.getElementById("catalog-list");
  if (!listEl) return;
  const q = (document.getElementById("cat-search")?.value || "").trim();
  const category = document.getElementById("cat-category")?.value || "";
  const status = document.getElementById("cat-status")?.value || "";
  const favOnly = Boolean(document.getElementById("cat-fav-only")?.checked);

  const params = new URLSearchParams({ include_score: "1" });
  if (q) params.set("q", q);
  if (category) params.set("category", category);
  if (status) params.set("status", status);
  if (favOnly) params.set("favorite", "1");

  listEl.innerHTML = `<p class="muted">Carregando catálogo…</p>`;
  try {
    const data = await api(`/templates?${params.toString()}`);
    const templates = data.templates || [];
    if (!templates.length) {
      listEl.innerHTML = `<p class="muted">Nenhum template encontrado com estes filtros. Salve templates no estúdio para montar o catálogo da equipe.</p>`;
      return;
    }

    listEl.innerHTML = templates
      .map((t) => {
        const score = t.lint_score ?? 100;
        const scoreCls = (t.lint_errors || 0) > 0 ? "err" : score >= 85 ? "ok" : "warn";
        const tagsHtml = (t.tags || [])
          .map((tg) => `<span class="cat-tag">#${escapeHtml(tg)}</span>`)
          .join("");
        return `
          <div class="cat-card" data-tid="${escapeHtml(t.id)}">
            <div class="cat-card-head">
              <div class="cat-title-row">
                <button type="button" class="star-btn ${t.is_favorite ? "active" : ""}" data-cat-fav="${escapeHtml(t.id)}" title="${t.is_favorite ? "Remover dos favoritos" : "Marcar como favorito"}">${t.is_favorite ? "★" : "☆"}</button>
                <strong>${escapeHtml(t.name)}</strong>
                <span class="badge ${scoreCls}" title="Nota do Auditor Anti-Fadiga">Score ${score}</span>
                <span class="cat-pill">${escapeHtml(CATEGORY_LABELS[t.category] || t.category || "Custom")}</span>
                <span class="cat-status st-${escapeHtml(t.approval_status || "draft")}">${escapeHtml(STATUS_LABELS[t.approval_status] || "Rascunho")}</span>
              </div>
              <div class="cat-actions">
                <button type="button" class="btn sm" data-cat-open="${escapeHtml(t.id)}">Abrir</button>
                <button type="button" class="btn primary sm" data-cat-clone="${escapeHtml(t.id)}">Clonar (1 clique)</button>
              </div>
            </div>
            <div class="muted small">${escapeHtml(t.description || "Sem descrição")} · Zabbix ${escapeHtml(t.version || "7.0")} · rev ${t.revision || 1} · por ${escapeHtml(t.updated_by || "local-dev")}</div>
            <div class="cat-meta-bar">
              <div class="cat-tags-wrap">${tagsHtml || `<span class="muted small">Sem tags</span>`}</div>
              <div class="cat-inline-edit">
                <select class="compact-select" data-cat-set-category="${escapeHtml(t.id)}" title="Categoria">
                  ${Object.entries(CATEGORY_LABELS)
                    .map(([k, lbl]) => `<option value="${k}" ${t.category === k ? "selected" : ""}>${escapeHtml(lbl)}</option>`)
                    .join("")}
                </select>
                <select class="compact-select" data-cat-set-status="${escapeHtml(t.id)}" title="Status de homologação">
                  ${Object.entries(STATUS_LABELS)
                    .map(([k, lbl]) => `<option value="${k}" ${t.approval_status === k ? "selected" : ""}>${escapeHtml(lbl)}</option>`)
                    .join("")}
                </select>
                <button type="button" class="btn ghost sm" data-cat-edit-tags="${escapeHtml(t.id)}" data-cur-tags="${escapeHtml((t.tags || []).join(", "))}">Tags</button>
              </div>
            </div>
          </div>`;
      })
      .join("");

    listEl.querySelectorAll("[data-cat-fav]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const tid = btn.dataset.catFav;
        const nextFav = !btn.classList.contains("active");
        try {
          await api(`/templates/${tid}/catalog-meta`, {
            method: "PATCH",
            body: JSON.stringify({ is_favorite: nextFav }),
          });
          await refreshCatalogList();
          await _deps.onReloadSaved?.();
        } catch (err) {
          _deps.toast?.(err.message, true);
        }
      });
    });

    listEl.querySelectorAll("[data-cat-set-category]").forEach((sel) => {
      sel.addEventListener("change", async () => {
        try {
          await api(`/templates/${sel.dataset.catSetCategory}/catalog-meta`, {
            method: "PATCH",
            body: JSON.stringify({ category: sel.value }),
          });
          _deps.toast?.("Categoria atualizada");
          await refreshCatalogList();
        } catch (err) {
          _deps.toast?.(err.message, true);
        }
      });
    });

    listEl.querySelectorAll("[data-cat-set-status]").forEach((sel) => {
      sel.addEventListener("change", async () => {
        try {
          await api(`/templates/${sel.dataset.catSetStatus}/catalog-meta`, {
            method: "PATCH",
            body: JSON.stringify({ approval_status: sel.value }),
          });
          _deps.toast?.("Status do catálogo atualizado");
          await refreshCatalogList();
        } catch (err) {
          _deps.toast?.(err.message, true);
        }
      });
    });

    listEl.querySelectorAll("[data-cat-edit-tags]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const next = window.prompt("Tags separadas por vírgula (ex.: proxmox, erp, anti-fadiga):", btn.dataset.curTags || "");
        if (next === null) return;
        try {
          await api(`/templates/${btn.dataset.catEditTags}/catalog-meta`, {
            method: "PATCH",
            body: JSON.stringify({ tags: next }),
          });
          _deps.toast?.("Tags atualizadas");
          await refreshCatalogList();
        } catch (err) {
          _deps.toast?.(err.message, true);
        }
      });
    });

    listEl.querySelectorAll("[data-cat-open]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const res = await api(`/templates/${btn.dataset.catOpen}`);
          document.getElementById("catalog-modal")?.classList.add("hidden");
          _deps.onLoadTemplate?.(res.template, { autoLayout: false });
          _deps.toast?.(`Template "${res.template.name}" aberto`);
        } catch (err) {
          _deps.toast?.(err.message, true);
        }
      });
    });

    listEl.querySelectorAll("[data-cat-clone]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const res = await api(`/templates/${btn.dataset.catClone}/clone`, {
            method: "POST",
            body: JSON.stringify({}),
          });
          document.getElementById("catalog-modal")?.classList.add("hidden");
          _deps.onLoadTemplate?.(res.template, { autoLayout: true });
          await _deps.onReloadSaved?.();
          _deps.toast?.(`Clonado como "${res.template.name}" com novos UUIDs!`);
        } catch (err) {
          _deps.toast?.(err.message, true);
        }
      });
    });
  } catch (err) {
    listEl.innerHTML = `<p class="muted">${escapeHtml(err.message)}</p>`;
  }
}

export async function openCatalogModal() {
  const modal = document.getElementById("catalog-modal");
  if (!modal) return;
  modal.classList.remove("hidden");
  await refreshCatalogList();
}

// =========================================================================
// 2. ENVIRONMENT PROMOTION FLOW (Lab -> Homolog -> Prod)
// =========================================================================

function currentPromoSignature() {
  const profId = document.getElementById("promo-profile-select")?.value || "adhoc";
  const exprSig = (state.template.triggers || []).map((t) => `${t.expression}|${t.recovery_expression}`).join(";");
  return `${profId}:${state.template.name}:${(state.template.items || []).length}:${exprSig.length}`;
}

async function loadPromoProfiles() {
  try {
    const res = await api("/environments");
    _promoProfiles = res.environments || [];
  } catch {
    _promoProfiles = [];
  }
  renderPromoProfileSelect();
}

function renderPromoProfileSelect() {
  const sel = document.getElementById("promo-profile-select");
  if (!sel) return;
  const matching = _promoProfiles.filter((p) => p.kind === _promoSelectedKind);
  const allList = matching.length ? matching : _promoProfiles;
  if (!allList.length) {
    sel.innerHTML = `<option value="">Nenhum perfil cadastrado — configure em Zabbix Dry-Run</option>`;
  } else {
    sel.innerHTML = allList
      .map(
        (p) =>
          `<option value="${p.id}">${escapeHtml(p.name)} (${escapeHtml(p.kind)} · ${escapeHtml(p.base_url)})${p.has_env_secret ? " · Token env OK" : ""}</option>`
      )
      .join("");
  }
  const modeSel = document.getElementById("promo-publish-mode");
  if (modeSel) {
    modeSel.value = _promoSelectedKind === "prod" ? "versioned" : "overwrite";
  }
  document.getElementById("promo-note-wrap")?.classList.toggle("hidden", _promoSelectedKind !== "prod");
}

function renderPromoteGate(gate) {
  const box = document.getElementById("promo-gate-box");
  const publishBtn = document.getElementById("promo-execute-btn");
  if (!box) return;

  const score = gate.lint?.score ?? 0;
  const minScore = gate.policy?.min_score ?? 0;
  const needsHardening = score < minScore || (gate.lint?.counts?.warning || 0) > 0;

  box.innerHTML = `
    <div class="sim-verdict ${gate.allowed ? "ok" : "warn"}">
      <div>
        <strong>${gate.allowed ? `Aprovado para promoção em ${escapeHtml(gate.policy.label)}!` : `Promoção bloqueada (${gate.blocking_count} requisito(s) pendente(s))`}</strong>
        <p>${escapeHtml(gate.policy.description || "")}</p>
      </div>
      <span class="badge ${gate.allowed ? "ok" : "warn"}">Score ${score}/100</span>
    </div>
    <ul class="promo-checklist">
      ${(gate.checks || [])
        .map(
          (c) => `
        <li class="promo-check ${c.passed ? "pass" : "fail"}">
          <span class="promo-icon">${c.passed ? "✔" : "✖"}</span>
          <div>
            <strong>${escapeHtml(c.label)}</strong>
            <div class="muted small">${escapeHtml(c.detail)}</div>
          </div>
        </li>`
        )
        .join("")}
    </ul>
    ${
      needsHardening
        ? `<div style="margin-top:8px;">
             <button type="button" id="promo-harden-btn" class="btn accent-btn sm">⚡ Aplicar Pacote Anti-Fadiga em Tudo (1 clique)</button>
           </div>`
        : ""
    }
  `;

  box.querySelector("#promo-harden-btn")?.addEventListener("click", async () => {
    await runHardenAllFromUi();
    await runPromoteCheck({ runDryRun: false });
  });

  if (publishBtn) {
    publishBtn.disabled = !gate.allowed || !document.getElementById("promo-confirm")?.checked;
  }
}

async function runPromoteCheck({ runDryRun = false } = {}) {
  _deps.syncMeta?.();
  const profId = document.getElementById("promo-profile-select")?.value;
  const token = (document.getElementById("promo-token")?.value || "").trim();
  const changeNote = (document.getElementById("promo-change-note")?.value || "").trim();
  const sig = currentPromoSignature();
  const alreadyDryOk = _promoDryRunPassedFor === sig;

  const payload = {
    template: state.template,
    target_kind: _promoSelectedKind,
    change_note: changeNote,
    dry_run_ok: alreadyDryOk ? true : undefined,
    run_dry_run: runDryRun,
  };
  if (profId) payload.profile_id = Number(profId);
  if (token) payload.token = token;

  try {
    const gate = await api("/zabbix/promote-check", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (runDryRun && gate.dry_run) {
      _promoDryRunPassedFor = sig;
      _deps.toast?.(`Dry-Run aprovado no Zabbix ${gate.dry_run.server_version}!`);
    }
    renderPromoteGate(gate);
    return gate;
  } catch (err) {
    const box = document.getElementById("promo-gate-box");
    if (box) {
      box.innerHTML = `<div class="sim-verdict warn"><strong>Erro ao validar promoção</strong><p>${escapeHtml(err.message)}</p></div>`;
    }
    return null;
  }
}

export async function runHardenAllFromUi() {
  _deps.syncMeta?.();
  try {
    pushHistorySnapshot();
    const res = await api("/lint/harden-all", {
      method: "POST",
      body: JSON.stringify({ template: state.template }),
    });
    _deps.onLoadTemplate?.(res.template, { autoLayout: false, lint: res.after, resetHistory: false });
    _deps.toast?.(
      res.applied_count > 0
        ? `Pacote Anti-Fadiga aplicado: ${res.applied_count} melhoria(s) (Score ${res.before.score} → ${res.after.score})`
        : `Template já está calibrado (Score ${res.after.score}/100)!`
    );
    return res;
  } catch (err) {
    _deps.toast?.(err.message, true);
    return null;
  }
}

export async function openPromoteModal() {
  const modal = document.getElementById("promote-modal");
  if (!modal) return;
  _deps.syncMeta?.();
  await loadPromoProfiles();
  document.querySelectorAll("[data-promo-stage]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.promoStage === _promoSelectedKind);
  });
  modal.classList.remove("hidden");
  await runPromoteCheck({ runDryRun: false });
}

export function initStage8Modals(deps = {}) {
  _deps = deps;

  // Catalog modal wiring
  document.getElementById("catalog-btn")?.addEventListener("click", openCatalogModal);
  document.getElementById("close-catalog-modal")?.addEventListener("click", () => {
    document.getElementById("catalog-modal")?.classList.add("hidden");
  });
  ["cat-search", "cat-category", "cat-status", "cat-fav-only"].forEach((id) => {
    const el = document.getElementById(id);
    el?.addEventListener(el.type === "search" ? "input" : "change", refreshCatalogList);
  });

  // Promotion modal wiring
  document.getElementById("promote-btn")?.addEventListener("click", openPromoteModal);
  document.getElementById("close-promote-modal")?.addEventListener("click", () => {
    document.getElementById("promote-modal")?.classList.add("hidden");
  });
  document.querySelectorAll("[data-promo-stage]").forEach((btn) => {
    btn.addEventListener("click", () => {
      _promoSelectedKind = btn.dataset.promoStage;
      document.querySelectorAll("[data-promo-stage]").forEach((b) => b.classList.toggle("active", b === btn));
      renderPromoProfileSelect();
      runPromoteCheck({ runDryRun: false });
    });
  });
  document.getElementById("promo-profile-select")?.addEventListener("change", () => runPromoteCheck({ runDryRun: false }));
  document.getElementById("promo-change-note")?.addEventListener("input", () => runPromoteCheck({ runDryRun: false }));
  document.getElementById("promo-confirm")?.addEventListener("change", () => runPromoteCheck({ runDryRun: false }));
  document.getElementById("promo-dryrun-btn")?.addEventListener("click", () => runPromoteCheck({ runDryRun: true }));

  document.getElementById("promo-execute-btn")?.addEventListener("click", async () => {
    const profId = document.getElementById("promo-profile-select")?.value;
    if (!profId) {
      _deps.toast?.("Selecione um perfil de servidor Zabbix primeiro.", true);
      return;
    }
    const token = (document.getElementById("promo-token")?.value || "").trim();
    const publishMode = document.getElementById("promo-publish-mode")?.value || "versioned";
    const changeNote = (document.getElementById("promo-change-note")?.value || "").trim();
    try {
      const res = await api("/zabbix/publish", {
        method: "POST",
        body: JSON.stringify({
          profile_id: Number(profId),
          token: token || undefined,
          template: state.template,
          format: "yaml",
          publish_mode: publishMode,
          confirm: true,
          enforce_quality_gate: true,
          dry_run_ok: _promoDryRunPassedFor === currentPromoSignature(),
          change_note: changeNote,
        }),
      });
      _deps.toast?.(`Promovido para '${res.environment}' como '${res.published_name}'!`);
      document.getElementById("promote-modal")?.classList.add("hidden");
    } catch (err) {
      _deps.toast?.(err.message, true);
    }
  });
}
