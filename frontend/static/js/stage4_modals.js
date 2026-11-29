/**
 * Stage 4 Modals:
 * 1. Step-by-Step Guided Wizard for non-specialists
 * 2. Revision History Viewer & 1-click Rollback
 * 3. Zabbix Version Diff Viewer (6.0 <-> 6.4 <-> 7.0)
 */

import { api, escapeHtml } from "./api.js";
import { state } from "./state.js";

let cbs = {};
let wizardCatalog = null;

async function ensureWizardCatalog() {
  if (wizardCatalog) return wizardCatalog;
  wizardCatalog = await api("/wizard/options");
  return wizardCatalog;
}

function renderWizardModulesForAsset(assetId) {
  const container = document.getElementById("wiz-modules-container");
  const refEl = document.getElementById("wiz-official-ref");
  const nameInput = document.getElementById("wiz-name");
  if (!container || !wizardCatalog) return;

  const asset = (wizardCatalog.assets || []).find((a) => a.id === assetId) || wizardCatalog.assets?.[0];
  if (!asset) return;
  if (refEl) refEl.textContent = `Ref. oficial: ${asset.official_ref}`;
  if (nameInput && !nameInput.value.trim()) {
    nameInput.placeholder = `Ex.: ${asset.default_name}`;
  }

  container.innerHTML = (asset.modules || [])
    .map(
      (m) => `<label class="inline-check wiz-mod-card">
        <input type="checkbox" name="wiz-module" value="${escapeHtml(m.id)}" ${m.recommended ? "checked" : ""} />
        <div>
          <strong>${escapeHtml(m.label)}</strong>
          <div class="muted small">${escapeHtml(m.hint || "")}</div>
        </div>
      </label>`
    )
    .join("");
}

export function initStage4Modals(callbacks) {
  cbs = callbacks;

  // 1. Wizard modal
  document.getElementById("wizard-btn")?.addEventListener("click", async () => {
    document.getElementById("wizard-modal")?.classList.remove("hidden");
    try {
      await ensureWizardCatalog();
      const assetSel = document.getElementById("wiz-asset");
      renderWizardModulesForAsset(assetSel?.value || "linux");
    } catch (err) {
      cbs.toast?.(err.message, true);
    }
  });
  document.getElementById("wiz-asset")?.addEventListener("change", (e) => {
    renderWizardModulesForAsset(e.target.value);
  });
  document.getElementById("close-wizard-modal")?.addEventListener("click", () => {
    document.getElementById("wizard-modal")?.classList.add("hidden");
  });
  document.getElementById("wizard-generate-btn")?.addEventListener("click", runWizard);

  // 2. Revisions modal
  document.getElementById("revisions-btn")?.addEventListener("click", openRevisionsModal);
  document.getElementById("close-revisions-modal")?.addEventListener("click", () => {
    document.getElementById("revisions-modal")?.classList.add("hidden");
  });

  // 3. Version Diff modal
  document.getElementById("diff-versions-btn")?.addEventListener("click", openDiffModal);
  document.getElementById("close-diff-modal")?.addEventListener("click", () => {
    document.getElementById("diff-modal")?.classList.add("hidden");
  });
  ["diff-from-version", "diff-to-version", "diff-format"].forEach((id) => {
    document.getElementById(id)?.addEventListener("change", refreshDiffView);
  });
}

async function runWizard() {
  const asset = document.getElementById("wiz-asset")?.value || "linux";
  const workload_profile = document.getElementById("wiz-workload")?.value || "balanced";
  const version = document.getElementById("wiz-version")?.value || "7.0";
  const name = document.getElementById("wiz-name")?.value.trim() || "";
  const modules = Array.from(document.querySelectorAll('input[name="wiz-module"]:checked')).map((el) => el.value);

  try {
    const res = await api("/wizard/generate", {
      method: "POST",
      body: JSON.stringify({ asset, workload_profile, version, name, modules }),
    });
    document.getElementById("wizard-modal")?.classList.add("hidden");
    cbs.onLoadTemplate?.(res.template, { autoLayout: true, lint: res.lint });
    cbs.toast?.(`Template "${res.template.name}" gerado pelo Assistente (score ${res.lint?.score ?? 100}/100)!`);
  } catch (err) {
    cbs.toast?.(err.message, true);
  }
}

async function openRevisionsModal() {
  const listEl = document.getElementById("revisions-list");
  if (!listEl) return;
  const tid = state.template.id;
  if (!state.saved.some((t) => t.id === tid)) {
    cbs.toast?.("Salve o template primeiro para consultar o histórico de revisões", true);
    return;
  }

  document.getElementById("revisions-modal")?.classList.remove("hidden");
  listEl.innerHTML = `<p class="muted">Carregando histórico de revisões…</p>`;

  try {
    const data = await api(`/templates/${tid}/revisions`);
    const revs = data.revisions || [];
    if (!revs.length) {
      listEl.innerHTML = `<p class="muted">Nenhuma revisão encontrada.</p>`;
      return;
    }
    listEl.innerHTML = revs
      .map(
        (r, idx) => `<div class="rev-row">
          <div>
            <strong>Revisão #${r.revision}</strong> ${idx === 0 ? '<span class="badge ok">Atual</span>' : ""}
            <div class="muted small">${escapeHtml(r.note || "Sem nota")} · por ${escapeHtml(r.changed_by)} · ${new Date(r.created_at).toLocaleString("pt-BR")}</div>
          </div>
          ${
            idx > 0
              ? `<button type="button" class="btn sm primary" data-restore-rev="${r.revision}">Restaurar</button>`
              : ""
          }
        </div>`
      )
      .join("");

    listEl.querySelectorAll("[data-restore-rev]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const revNum = Number(btn.dataset.restoreRev);
        try {
          const res = await api(`/templates/${tid}/revisions/${revNum}/restore`, { method: "POST" });
          document.getElementById("revisions-modal")?.classList.add("hidden");
          cbs.onLoadTemplate?.(res.template, { autoLayout: false });
          await cbs.onReloadSaved?.();
          cbs.toast?.(`Restaurado da revisão #${revNum} (nova rev #${res.template.revision})`);
        } catch (err) {
          cbs.toast?.(err.message, true);
        }
      });
    });
  } catch (err) {
    listEl.innerHTML = `<p class="muted">Erro: ${escapeHtml(err.message)}</p>`;
  }
}

async function openDiffModal() {
  cbs.syncMeta?.();
  if (!state.template.name) {
    cbs.toast?.("Informe um Nome para o template antes de comparar versões", true);
    return;
  }
  document.getElementById("diff-modal")?.classList.remove("hidden");
  await refreshDiffView();
}

async function refreshDiffView() {
  const from_version = document.getElementById("diff-from-version")?.value || "6.0";
  const to_version = document.getElementById("diff-to-version")?.value || "7.0";
  const format = document.getElementById("diff-format")?.value || "yaml";
  const hlEl = document.getElementById("diff-highlights");
  const codeEl = document.getElementById("diff-output");
  if (!codeEl) return;

  codeEl.textContent = "Calculando diferenças…";
  try {
    const res = await api("/export/diff", {
      method: "POST",
      body: JSON.stringify({ template: state.template, from_version, to_version, format }),
    });
    if (hlEl) {
      hlEl.innerHTML = (res.highlights || []).length
        ? `<div class="human-summary"><strong>Mudanças principais (${from_version} → ${to_version}):</strong><ul>${res.highlights.map((h) => `<li>${escapeHtml(h)}</li>`).join("")}</ul></div>`
        : `<div class="human-summary">Nenhuma mudança estrutural crítica entre Zabbix ${escapeHtml(from_version)} e ${escapeHtml(to_version)}.</div>`;
    }
    if (!res.diff_lines?.length) {
      codeEl.innerHTML = `<span class="muted">Saída idêntica entre ${escapeHtml(from_version)} e ${escapeHtml(to_version)}.</span>`;
    } else {
      codeEl.innerHTML = res.diff_lines
        .map((ln) => {
          const cls = ln.startsWith("+") && !ln.startsWith("+++")
            ? "diff-add"
            : ln.startsWith("-") && !ln.startsWith("---")
            ? "diff-del"
            : ln.startsWith("@@")
            ? "diff-hunk"
            : "";
          return `<div class="${cls}">${escapeHtml(ln)}</div>`;
        })
        .join("");
    }
  } catch (err) {
    codeEl.textContent = `Erro ao comparar versões: ${err.message}`;
  }
}
