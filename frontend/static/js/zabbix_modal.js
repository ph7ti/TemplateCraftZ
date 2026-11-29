/**
 * Zabbix Lab / Homolog Dry-Run (`configuration.importcompare`) & Controlled Publish Modal.
 *
 * Tokens entered in this modal stay in memory/session only and are NEVER stored in the DB.
 */

import { api, escapeHtml } from "./api.js";
import { state } from "./state.js";

let modalCallbacks = {};

export function initZabbixModal(cbs) {
  modalCallbacks = cbs;

  document.getElementById("zabbix-lab-btn")?.addEventListener("click", async () => {
    await loadEnvironments();
    document.getElementById("zabbix-modal")?.classList.remove("hidden");
  });
  document.getElementById("close-zabbix-modal")?.addEventListener("click", closeZabbixModal);
  document.getElementById("zbx-profile-select")?.addEventListener("change", onProfileSelectionChange);
  document.getElementById("zbx-toggle-save-profile")?.addEventListener("click", () => {
    document.getElementById("zbx-save-profile-box")?.classList.toggle("hidden");
  });
  document.getElementById("zbx-save-profile-btn")?.addEventListener("click", saveEnvironmentProfile);
  document.getElementById("zbx-test-btn")?.addEventListener("click", runTestConnection);
  document.getElementById("zbx-dry-run-btn")?.addEventListener("click", runDryRun);
  document.getElementById("zbx-publish-btn")?.addEventListener("click", runPublish);
  document.getElementById("zbx-search-remote-btn")?.addEventListener("click", searchRemoteTemplates);
  document.getElementById("zbx-publish-mode")?.addEventListener("change", (e) => {
    document.getElementById("zbx-version-tag-wrap")?.classList.toggle("hidden", e.target.value !== "versioned");
  });
}

export async function openZabbixModal() {
  await loadEnvironments();
  document.getElementById("zabbix-modal")?.classList.remove("hidden");
}

function closeZabbixModal() {
  document.getElementById("zabbix-modal")?.classList.add("hidden");
}

export async function loadEnvironments() {
  try {
    const data = await api("/environments");
    state.environments = data.environments || [];
    renderEnvironmentSelect();
  } catch {
    state.environments = [];
  }
}

function renderEnvironmentSelect() {
  const sel = document.getElementById("zbx-profile-select");
  if (!sel) return;
  const current = sel.value;
  sel.innerHTML = `<option value="">— Conexão direta (Lab ad-hoc) —</option>` +
    state.environments
      .map(
        (e) =>
          `<option value="${e.id}">[${e.kind.toUpperCase()}] ${escapeHtml(e.name)} (${escapeHtml(e.base_url)} · Zabbix ${escapeHtml(e.zabbix_version)})${e.has_env_token ? " · token via ENV" : ""}</option>`
      )
      .join("");
  if (current && state.environments.some((e) => String(e.id) === current)) {
    sel.value = current;
  }
  onProfileSelectionChange();
}

function onProfileSelectionChange() {
  const sel = document.getElementById("zbx-profile-select");
  const adhocFields = document.getElementById("zbx-adhoc-fields");
  const policyNote = document.getElementById("zbx-policy-note");
  const env = state.environments.find((e) => String(e.id) === sel?.value);

  if (env) {
    adhocFields?.classList.add("hidden");
    if (policyNote) {
      policyNote.classList.remove("hidden");
      policyNote.textContent =
        env.kind === "prod"
          ? `Política PROD: Dry-run obrigatório. Publicação direta ${env.allow_direct_import ? "liberada apenas para role publisher" : "BLOQUEADA por segurança"}.`
          : `Ambiente ${env.kind.toUpperCase()} (${env.base_url}) · ${env.has_env_token ? `Token carregado de ${env.secret_env_var}` : "Informe o API Token abaixo apenas para esta sessão"}.`;
    }
  } else {
    adhocFields?.classList.remove("hidden");
    policyNote?.classList.add("hidden");
  }
}

function collectTargetPayload() {
  const profileId = document.getElementById("zbx-profile-select")?.value || "";
  const token = document.getElementById("zbx-session-token")?.value.trim() || "";
  const payload = { token };
  if (profileId) {
    payload.profile_id = Number(profileId);
  } else {
    payload.base_url = document.getElementById("zbx-base-url")?.value.trim() || "";
    payload.verify_tls = document.getElementById("zbx-verify-tls")?.checked ?? true;
    payload.zabbix_version = state.template.version || "7.0";
  }
  return payload;
}

function setResultBox(html, kind = "info") {
  const box = document.getElementById("zbx-result-box");
  if (!box) return;
  box.classList.remove("hidden", "info", "ok", "err");
  box.classList.add(kind);
  box.innerHTML = html;
}

async function saveEnvironmentProfile() {
  const name = document.getElementById("zbx-prof-name")?.value.trim() || "";
  const kind = document.getElementById("zbx-prof-kind")?.value || "lab";
  const base_url = document.getElementById("zbx-base-url")?.value.trim() || "";
  const secret_env_var = document.getElementById("zbx-prof-envvar")?.value.trim() || "";
  const verify_tls = document.getElementById("zbx-verify-tls")?.checked ?? true;

  try {
    const res = await api("/environments", {
      method: "POST",
      body: JSON.stringify({
        name,
        kind,
        base_url,
        zabbix_version: state.template.version || "7.0",
        secret_env_var,
        verify_tls,
        allow_direct_import: kind === "lab",
      }),
    });
    await loadEnvironments();
    document.getElementById("zbx-profile-select").value = String(res.environment.id);
    onProfileSelectionChange();
    document.getElementById("zbx-save-profile-box")?.classList.add("hidden");
    modalCallbacks.toast?.(`Perfil "${res.environment.name}" salvo com sucesso`);
  } catch (err) {
    modalCallbacks.toast?.(err.message, true);
  }
}

async function runTestConnection() {
  setResultBox("Testando conexão JSON-RPC com o servidor Zabbix…", "info");
  try {
    const res = await api("/zabbix/test-connection", {
      method: "POST",
      body: JSON.stringify(collectTargetPayload()),
    });
    setResultBox(
      `<strong>Conexão bem-sucedida!</strong><br/>
      Endpoint: <code>${escapeHtml(res.rpc_url)}</code><br/>
      Versão detectada: <strong>Zabbix ${escapeHtml(res.version)}</strong> (exportação automática em <strong>${escapeHtml(res.export_version)}</strong>)<br/>
      Autenticação via API Token: <strong>${res.authenticated ? "Válida ✓" : "Não informada (somente versão)"}</strong>`,
      "ok"
    );
  } catch (err) {
    setResultBox(`<strong>Falha na conexão:</strong> ${escapeHtml(err.message)}`, "err");
  }
}

async function runDryRun() {
  modalCallbacks.syncMeta?.();
  if (!state.template.name) {
    modalCallbacks.toast?.("Informe um Nome para o template antes do Dry-Run", true);
    return;
  }
  setResultBox("Executando configuration.importcompare (Dry-Run sem escrita)…", "info");
  try {
    const res = await api("/zabbix/dry-run", {
      method: "POST",
      body: JSON.stringify({
        ...collectTargetPayload(),
        format: "yaml",
        template: state.template,
      }),
    });
    const diffJson = JSON.stringify(res.diff, null, 2);
    const hasDiff = res.diff && Object.keys(res.diff).length > 0;
    setResultBox(
      `<strong>Dry-Run aprovado pelo Zabbix ${escapeHtml(res.zabbix_version)}!</strong> (Nenhuma alteração gravada no servidor)<br/>
      <div class="muted small" style="margin:6px 0;">${hasDiff ? "Diff retornado por configuration.importcompare:" : "Template idêntico ao existente no Zabbix (sem diferenças)."}</div>
      <pre class="code-preview" style="max-height:220px;">${escapeHtml(diffJson)}</pre>`,
      "ok"
    );
  } catch (err) {
    setResultBox(`<strong>Erro retornado pelo Zabbix no Dry-Run:</strong><br/>${escapeHtml(err.message)}`, "err");
  }
}

async function runPublish() {
  modalCallbacks.syncMeta?.();
  const confirmed = document.getElementById("zbx-publish-confirm")?.checked;
  if (!confirmed) {
    modalCallbacks.toast?.("Marque a caixa de confirmação explícita antes de publicar no Zabbix", true);
    return;
  }
  if (!state.template.name) {
    modalCallbacks.toast?.("Informe um Nome para o template antes de publicar", true);
    return;
  }
  const publish_mode = document.getElementById("zbx-publish-mode")?.value || "create";
  const version_tag = document.getElementById("zbx-version-tag")?.value.trim() || "";
  setResultBox(`Validando com importcompare e exportando (${publish_mode}) para o Zabbix…`, "info");
  try {
    const res = await api("/zabbix/publish", {
      method: "POST",
      body: JSON.stringify({
        ...collectTargetPayload(),
        format: "yaml",
        publish_mode,
        version_tag,
        confirm: true,
        template: state.template,
      }),
    });
    setResultBox(
      `<strong>Template "${escapeHtml(res.published_name || state.template.name)}" exportado com sucesso para o Zabbix ${escapeHtml(res.zabbix_version)}!</strong><br/>
      Modo: <strong>${escapeHtml(res.publish_mode)}</strong> · Ação registrada no Audit Log.`,
      "ok"
    );
    modalCallbacks.toast?.(`Template exportado para o Zabbix (${res.publish_mode})!`);
  } catch (err) {
    setResultBox(`<strong>Publicação recusada/erro:</strong><br/>${escapeHtml(err.message)}`, "err");
  }
}

async function searchRemoteTemplates() {
  const listEl = document.getElementById("zbx-remote-list");
  if (!listEl) return;
  const search = document.getElementById("zbx-remote-search")?.value.trim() || "";
  listEl.innerHTML = `<p class="muted small">Buscando templates no Zabbix…</p>`;
  try {
    const res = await api("/zabbix/templates", {
      method: "POST",
      body: JSON.stringify({ ...collectTargetPayload(), search, limit: 25 }),
    });
    const tpls = res.templates || [];
    if (!tpls.length) {
      listEl.innerHTML = `<p class="muted small">Nenhum template encontrado com esse filtro.</p>`;
      return;
    }
    listEl.innerHTML = tpls
      .map(
        (t) => `<div class="rev-row">
          <div>
            <strong>${escapeHtml(t.name)}</strong>
            <div class="muted small">ID: ${escapeHtml(t.templateid)} · ${escapeHtml(t.host)}</div>
          </div>
          <button type="button" class="btn sm primary" data-pull-tid="${escapeHtml(t.templateid)}">Puxar e Customizar</button>
        </div>`
      )
      .join("");

    listEl.querySelectorAll("[data-pull-tid]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const templateid = btn.dataset.pullTid;
        const clone_as_custom = document.getElementById("zbx-pull-clone")?.checked ?? true;
        setResultBox("Exportando template do Zabbix e montando blocos…", "info");
        try {
          const pulled = await api("/zabbix/pull", {
            method: "POST",
            body: JSON.stringify({ ...collectTargetPayload(), templateid, clone_as_custom }),
          });
          closeZabbixModal();
          modalCallbacks.onPullTemplate?.(pulled.template, pulled.lint);
          modalCallbacks.toast?.(`Template "${pulled.template.name}" puxado do Zabbix!`);
        } catch (err) {
          setResultBox(`<strong>Falha ao puxar template:</strong> ${escapeHtml(err.message)}`, "err");
        }
      });
    });
  } catch (err) {
    listEl.innerHTML = `<p class="muted small">Erro: ${escapeHtml(err.message)}</p>`;
  }
}
