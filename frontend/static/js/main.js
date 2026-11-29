/**
 * Main TemplateCraftZ Studio Orchestrator.
 * Connects the 3 synchronized editing modes:
 *   1. Block Mode (Node-RED / n8n style typed graph)
 *   2. Guided Visual Mode (Plain-Portuguese list + Guided Trigger Builder)
 *   3. Advanced Mode (Direct Zabbix expressions + Live YAML/XML Preview)
 */

import { API_BASE, api, escapeHtml, getCookie, zabbixUuid } from "./api.js";
import { initBlockEditor, renderBlockEditor } from "./block_editor.js";
import { closeDocsDrawer, loadDocsForVersion, openDocsDrawer } from "./docs_drawer.js";
import { renderInspector } from "./inspector.js";
import {
  autoLayoutFlow,
  blankTemplate,
  canRedo,
  canUndo,
  clearHistory,
  duplicateNodeById,
  ensureMacro,
  getBoundItemsForTrigger,
  normalizeTemplateClient,
  pushHistorySnapshot,
  redoTemplate,
  state,
  undoTemplate,
} from "./state.js";
import { initStage4Modals } from "./stage4_modals.js";
import { initStage8Modals, runHardenAllFromUi } from "./stage8_modals.js";
import { initSimulatorModal, openSimulatorModal } from "./simulator_modal.js";
import { initZabbixModal, openZabbixModal } from "./zabbix_modal.js";

let previewTimer = null;

function toast(message, isError = false) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = message;
  el.classList.remove("hidden");
  el.classList.toggle("error", isError);
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.add("hidden"), 3400);
}

function syncMetaInputs() {
  document.getElementById("tpl-name").value = state.template.name || "";
  document.getElementById("tpl-description").value = state.template.description || "";
  document.getElementById("tpl-version").value = state.template.version || "7.0";
  document.getElementById("tpl-groups").value = (state.template.groups || []).join(", ");
}

function readMetaInputs() {
  const name = document.getElementById("tpl-name").value.trim();
  state.template.name = name;
  state.template.template = name;
  state.template.description = document.getElementById("tpl-description").value.trim();
  state.template.version = document.getElementById("tpl-version").value;
  state.template.groups = document.getElementById("tpl-groups").value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function syncHistoryButtons() {
  const undoBtn = document.getElementById("undo-btn");
  const redoBtn = document.getElementById("redo-btn");
  if (undoBtn) undoBtn.disabled = !canUndo();
  if (redoBtn) redoBtn.disabled = !canRedo();
}

function setTemplate(tpl, { autoLayout = true, resetHistory = true } = {}) {
  if (resetHistory) clearHistory();
  state.template = normalizeTemplateClient(tpl);
  if (autoLayout) autoLayoutFlow({ force: false });
  state.selectedId = null;
  syncMetaInputs();
  loadDocsForVersion(state.template.version);
  renderAll();
  renderSaved();
  syncHistoryButtons();
}

function setMode(nextMode) {
  state.mode = nextMode;
  document.querySelectorAll("[data-mode]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.mode === nextMode);
  });
  document.getElementById("mode-block-view")?.classList.toggle("hidden", nextMode !== "block");
  document.getElementById("mode-guided-view")?.classList.toggle("hidden", nextMode !== "guided");
  document.getElementById("mode-advanced-view")?.classList.toggle("hidden", nextMode !== "advanced");
  renderAll();
}

function addBlock(type) {
  readMetaInputs();
  pushHistorySnapshot();
  const id = zabbixUuid();
  let node;
  if (type === "item") {
    node = {
      id,
      uuid: id,
      name: "Nova métrica",
      key_: `custom.item.${id.slice(0, 6)}`,
      type: "Zabbix agent",
      value_type: "float",
      interval: "1m",
      units: "%",
      description: "",
      history: "30d",
      trends: "365d",
      snmp_oid: "",
      master_item_key: "",
      http: {},
      preprocessing: [],
      tags: [],
      enabled: true,
    };
    state.template.items.push(node);
  } else if (type === "trigger") {
    const firstItem = state.template.items[0];
    const firstKey = firstItem?.key_ || "system.cpu.util";
    node = {
      id,
      uuid: id,
      name: firstItem ? `Alerta: ${firstItem.name}` : "Nova trigger sustentada",
      expression: `min(/TEMPLATE/${firstKey},30m)>90`,
      recovery_mode: "recovery_expression",
      recovery_expression: `max(/TEMPLATE/${firstKey},10m)<75`,
      priority: "high",
      opdata: "Atual: {ITEM.LASTVALUE1}",
      description: "",
      manual_close: false,
      enabled: true,
      builder_meta: {
        item_key: firstKey,
        item_name: firstItem?.name || firstKey,
        mode: "sustained_above",
        threshold: "90",
        duration: "30m",
        hysteresis_enabled: true,
        recovery_threshold: "75",
        recovery_duration: "10m",
        exclude_window_enabled: false,
        exclude_start: "01:00",
        exclude_end: "05:00",
        manual_close: false,
      },
    };
    state.template.triggers.push(node);
  } else if (type === "lld") {
    node = {
      id,
      uuid: id,
      name: "Nova descoberta (LLD)",
      key_: `custom.lld.discovery.${id.slice(0, 4)}`,
      type: "Zabbix agent",
      interval: "1h",
      lifetime: "7d",
      enabled_lifetime: "",
      description: "",
      enabled: true,
      snmp_oid: "",
      master_item_key: "",
      filter: { evaltype: "AND_OR", formula: "", conditions: [] },
      item_prototypes: [],
      trigger_prototypes: [],
    };
    state.template.discovery_rules.push(node);
  } else {
    node = {
      id: `macro-${id.slice(0, 12)}`,
      macro: `{$MACRO_${id.slice(0, 4).toUpperCase()}}`,
      value: "90",
      type: "text",
      description: "",
    };
    state.template.macros.push(node);
  }
  state.selectedId = node.id;
  autoLayoutFlow({ force: false });
  renderAll();
}

function removeNode(id) {
  readMetaInputs();
  pushHistorySnapshot();
  const tpl = state.template;
  tpl.flow_layout.resources = (tpl.flow_layout.resources || []).filter((r) => r.id !== id);
  tpl.items = tpl.items.filter((i) => i.id !== id);
  tpl.triggers = tpl.triggers.filter((t) => t.id !== id);
  tpl.macros = tpl.macros.filter((m) => m.id !== id);
  tpl.discovery_rules = tpl.discovery_rules.filter((r) => r.id !== id);
  tpl.flow_layout.edges = (tpl.flow_layout.edges || []).filter((e) => e.from !== id && e.to !== id);
  delete tpl.flow_layout.nodes[id];
  if (state.selectedId === id) state.selectedId = null;
  renderAll();
}

function mergeRecipeIntoCurrent(recipe) {
  readMetaInputs();
  pushHistorySnapshot();
  const existingKeys = new Set(state.template.items.map((i) => i.key_));
  const existingMacros = new Set(state.template.macros.map((m) => m.macro));
  const existingLldKeys = new Set(state.template.discovery_rules.map((r) => r.key_));
  let added = 0;

  for (const item of recipe.items || []) {
    if (!existingKeys.has(item.key_)) {
      const id = zabbixUuid();
      state.template.items.push({ ...structuredClone(item), id, uuid: id });
      existingKeys.add(item.key_);
      added += 1;
    }
  }
  for (const trig of recipe.triggers || []) {
    const id = zabbixUuid();
    state.template.triggers.push({ ...structuredClone(trig), id, uuid: id });
    added += 1;
  }
  for (const macro of recipe.macros || []) {
    if (!existingMacros.has(macro.macro)) {
      state.template.macros.push({ ...structuredClone(macro), id: `macro-${zabbixUuid().slice(0, 12)}` });
      existingMacros.add(macro.macro);
      added += 1;
    }
  }
  for (const rule of recipe.discovery_rules || []) {
    if (!existingLldKeys.has(rule.key_)) {
      const id = zabbixUuid();
      state.template.discovery_rules.push({ ...structuredClone(rule), id, uuid: id });
      existingLldKeys.add(rule.key_);
      added += 1;
    }
  }
  if (!state.template.name) {
    state.template.name = recipe.title;
    state.template.template = recipe.title;
    syncMetaInputs();
  }
  autoLayoutFlow({ force: true });
  renderAll();
  toast(`Receita "${recipe.title}" mesclada (+${added} blocos)`);
}

function renderGuidedList(containerId) {
  const container = document.getElementById(containerId);
  if (!container) return;

  const tpl = state.template;
  const allNodes = [
    ...tpl.items.map((n) => ({ kind: "item", data: n })),
    ...tpl.triggers.map((n) => ({ kind: "trigger", data: n })),
    ...tpl.discovery_rules.map((n) => ({ kind: "lld", data: n })),
    ...tpl.macros.map((n) => ({ kind: "macro", data: n })),
  ];

  const q = (state.guidedSearch || "").toLowerCase();
  const filtered = allNodes.filter(({ kind, data }) => {
    if (state.guidedFilter !== "all" && kind !== state.guidedFilter) return false;
    if (!q) return true;
    const text = `${data.name || ""} ${data.key_ || ""} ${data.macro || ""} ${data.expression || ""}`.toLowerCase();
    return text.includes(q);
  });

  if (!filtered.length) {
    container.innerHTML = `<div class="canvas-empty"><p>Nenhum bloco encontrado.</p><p class="muted">Adicione blocos à esquerda, carregue um template base ou importe um YAML/XML.</p></div>`;
    return;
  }

  container.innerHTML = "";
  for (const { kind, data } of filtered) {
    const el = document.createElement("div");
    el.className = `node ${kind}${state.selectedId === data.id ? " selected" : ""}`;
    el.dataset.id = data.id;
    const sub =
      kind === "item"
        ? `${data.type || "Zabbix agent"} · ${data.key_} · ${data.interval}`
        : kind === "trigger"
        ? `${data.priority}${data.recovery_mode === "recovery_expression" ? " · histerese" : ""} · ${data.expression}`
        : kind === "lld"
        ? `${data.key_} · ${(data.item_prototypes || []).length} protótipos`
        : `${data.value || "(sem valor)"}${data.description ? ` · ${data.description}` : ""}`;

    let extraBadge = "";
    if (kind === "trigger") {
      const bound = getBoundItemsForTrigger(data);
      extraBadge = bound.length
        ? `<span class="binding-pill bound inline-pill">🔗 ${escapeHtml(bound.map((i) => i.name).join(" + "))}</span>`
        : `<span class="binding-pill unbound inline-pill">⚠ Sem métrica vinculada</span>`;
    }

    el.innerHTML = `
      <span class="chip ${kind}">${kind}</span>
      <div class="grow">
        <div class="title">${escapeHtml(data.name || data.macro || "Sem nome")} ${extraBadge}</div>
        <div class="sub">${escapeHtml(sub)}</div>
      </div>
      <button type="button" class="remove" title="Remover">×</button>
    `;
    el.querySelector(".remove").addEventListener("click", (e) => {
      e.stopPropagation();
      removeNode(data.id);
    });
    el.addEventListener("click", () => {
      state.selectedId = data.id;
      renderAll();
    });
    container.appendChild(el);
  }
}

async function refreshAdvancedLivePreview() {
  if (state.mode !== "advanced") return;
  const codeEl = document.getElementById("adv-preview-code");
  if (!codeEl) return;
  readMetaInputs();
  if (!state.template.name) {
    codeEl.textContent = "# Informe um Nome para o template para visualizar o YAML/XML oficial em tempo real.";
    return;
  }
  const fmt = document.getElementById("adv-preview-format")?.value || "yaml";
  try {
    const data = await api(`/export?format=${fmt}&version=${encodeURIComponent(state.template.version)}&inline=1`, {
      method: "POST",
      body: JSON.stringify(state.template),
    });
    codeEl.textContent = data.content;
  } catch (err) {
    codeEl.textContent = `# Aguardando correção para exportar:\n# ${err.message}`;
  }
}

function scheduleAdvancedPreview() {
  clearTimeout(previewTimer);
  previewTimer = setTimeout(refreshAdvancedLivePreview, 220);
}

const editorCallbacks = {
  toast,
  onSelect: () => renderInspector(editorCallbacks),
  onRemove: removeNode,
  onDuplicate: (id) => {
    const copy = duplicateNodeById(id);
    if (copy) {
      autoLayoutFlow({ force: false });
      renderAll();
      toast("Bloco duplicado");
    }
  },
  onSwitchMode: setMode,
  onSimulate: (id) => openSimulatorModal(id),
  onChange: ({ keepInspector = false } = {}) => {
    if (state.mode === "block") renderBlockEditor();
    if (state.mode === "guided") renderGuidedList("guided-list");
    if (state.mode === "advanced") {
      renderGuidedList("advanced-list");
      scheduleAdvancedPreview();
    }
    if (!keepInspector) renderInspector(editorCallbacks);
    syncHistoryButtons();
  },
};

function renderAll() {
  if (state.mode === "block") renderBlockEditor();
  if (state.mode === "guided") renderGuidedList("guided-list");
  if (state.mode === "advanced") {
    renderGuidedList("advanced-list");
    scheduleAdvancedPreview();
  }
  renderInspector(editorCallbacks);
  syncHistoryButtons();
}

async function runLint() {
  readMetaInputs();
  if (!state.template.name) {
    toast("Informe o nome do template antes de auditar", true);
    return;
  }
  try {
    const report = await api("/lint", { method: "POST", body: JSON.stringify(state.template) });
    renderLintReport(report);
  } catch (err) {
    toast(err.message, true);
  }
}

function renderLintReport(report) {
  state.lintReport = report;
  const panel = document.getElementById("lint-panel");
  const results = document.getElementById("lint-results");
  const badge = document.getElementById("lint-badge");
  panel.classList.remove("hidden");
  badge.classList.remove("hidden", "ok", "warn", "err");
  badge.textContent = `${report.score}`;
  badge.classList.add(report.counts.error > 0 ? "err" : report.counts.warning > 0 ? "warn" : "ok");

  if (!report.findings.length) {
    results.innerHTML = `<div class="lint-item info">Excelente! Nenhum erro ou risco de fadiga encontrado (Score 100/100).</div>`;
    return;
  }

  results.innerHTML = report.findings
    .map(
      (f, idx) => `<div class="lint-item ${f.severity}">
        <div class="lint-row">
          <div>
            <strong>[${f.severity.toUpperCase()}]</strong> ${escapeHtml(f.message)}
            ${f.suggestion ? `<div class="lint-suggestion">Dica: ${escapeHtml(f.suggestion)}</div>` : ""}
          </div>
          <div class="lint-actions">
            ${f.doc_topic ? `<button type="button" class="btn ghost sm" data-lint-doc="${escapeHtml(f.doc_topic)}">Doc ?</button>` : ""}
            ${f.quick_fix ? `<button type="button" class="btn primary sm" data-quick-fix="${idx}">${escapeHtml(f.quick_fix.label)}</button>` : ""}
          </div>
        </div>
      </div>`
    )
    .join("");

  results.querySelectorAll("[data-lint-doc]").forEach((btn) => {
    btn.addEventListener("click", () => openDocsDrawer(btn.dataset.lintDoc));
  });

  results.querySelectorAll("[data-quick-fix]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const finding = report.findings[Number(btn.dataset.quickFix)];
      if (!finding?.quick_fix) return;
      try {
        pushHistorySnapshot();
        const res = await api("/lint/quick-fix", {
          method: "POST",
          body: JSON.stringify({
            template: state.template,
            code: finding.quick_fix.code,
            entity_id: finding.quick_fix.entity_id,
            param: finding.quick_fix.param || "",
          }),
        });
        state.template = normalizeTemplateClient(res.template);
        autoLayoutFlow({ force: false });
        renderAll();
        renderLintReport(res.lint);
        toast(`Correção aplicada! Novo score: ${res.lint.score}/100`);
      } catch (err) {
        toast(err.message, true);
      }
    });
  });
}

async function saveTemplate() {
  readMetaInputs();
  const id = state.template.id;
  try {
    let data;
    if (state.saved.some((t) => t.id === id)) {
      data = await api(`/templates/${id}`, { method: "PUT", body: JSON.stringify(state.template) });
    } else {
      data = await api("/templates", { method: "POST", body: JSON.stringify(state.template) });
    }
    setTemplate(data.template, { autoLayout: false });
    await loadSaved();
    toast(`Template salvo (rev ${data.template.revision || 1})`);
  } catch (err) {
    toast(err.message, true);
  }
}

function downloadExport(format) {
  readMetaInputs();
  const url = `${API_BASE}/export?format=${format}&version=${encodeURIComponent(state.template.version)}`;
  fetch(url, {
    method: "POST",
    body: JSON.stringify(state.template),
    headers: { "Content-Type": "application/json", "X-CSRFToken": getCookie("csrftoken") },
  })
    .then(async (r) => {
      if (!r.ok) {
        const err = await r.json().catch(() => ({}));
        throw new Error(err.error || "Falha ao exportar");
      }
      return r.blob();
    })
    .then((blob) => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${state.template.name || "template"}.${format}`;
      a.click();
      URL.revokeObjectURL(a.href);
      toast(`Exportado em ${format.toUpperCase()} (Zabbix ${state.template.version})`);
    })
    .catch((err) => toast(err.message, true));
}

async function handleImport() {
  const txt = document.getElementById("import-text");
  const content = txt.value.trim();
  if (!content) {
    toast("Cole um YAML/XML ou selecione um arquivo primeiro", true);
    return;
  }
  try {
    const data = await api("/import", { method: "POST", body: JSON.stringify({ content }) });
    setTemplate(data.template, { autoLayout: true });
    document.getElementById("import-modal").classList.add("hidden");
    txt.value = "";
    document.getElementById("import-file").value = "";
    if (data.lint) renderLintReport(data.lint);
    toast(`Template "${data.template.name}" importado (Zabbix ${data.template.version})`);
  } catch (err) {
    toast(err.message, true);
  }
}

async function loadCatalogs() {
  const [blocksRes, basesRes, recipesRes, lldRes] = await Promise.all([
    api("/blocks/catalog"),
    api("/base-templates"),
    api("/recipes"),
    api("/lld/presets"),
  ]);
  state.blockCatalog = blocksRes;
  state.lldPresets = lldRes.presets || [];
  renderBaseTemplates(basesRes.templates || []);
  renderRecipes(recipesRes.recipes || []);
  renderLldPresets(state.lldPresets);
  await loadDocsForVersion(state.template.version);
}

function addLldPreset(preset) {
  readMetaInputs();
  if (state.template.discovery_rules.some((r) => r.key_ === preset.rule.key_)) {
    toast(`A regra LLD "${preset.rule.name}" (${preset.rule.key_}) já existe no template`, true);
    return;
  }
  pushHistorySnapshot();
  const id = zabbixUuid();
  const rule = {
    ...structuredClone(preset.rule),
    id,
    uuid: id,
    item_prototypes: (preset.rule.item_prototypes || []).map((ip) => {
      const pid = zabbixUuid();
      return { ...ip, id: pid, uuid: pid };
    }),
    trigger_prototypes: (preset.rule.trigger_prototypes || []).map((tp) => {
      const tid = zabbixUuid();
      return { ...tp, id: tid, uuid: tid };
    }),
  };
  state.template.discovery_rules.push(rule);
  for (const m of preset.macros || []) {
    ensureMacro(m.macro, m.value, m.description || "");
  }
  state.selectedId = id;
  autoLayoutFlow({ force: false });
  renderAll();
  toast(`Preset LLD "${preset.title}" adicionado (+${rule.item_prototypes.length} protótipos)`);
}

function renderLldPresets(presets) {
  const el = document.getElementById("lld-presets-list");
  if (!el) return;
  el.innerHTML = "";
  for (const preset of presets) {
    const row = document.createElement("div");
    row.className = "saved-item";
    row.innerHTML = `<span class="recipe-title">${escapeHtml(preset.title)}</span><button type="button" class="merge-btn">+ LLD</button>`;
    row.addEventListener("click", () => addLldPreset(preset));
    el.appendChild(row);
  }
}

function renderBaseTemplates(templates) {
  const el = document.getElementById("base-templates-list");
  el.innerHTML = "";
  for (const template of templates) {
    const item = document.createElement("div");
    item.className = "saved-item";
    item.textContent = template.title;
    item.addEventListener("click", () => {
      const next = blankTemplate();
      next.name = template.title;
      next.template = template.title;
      next.description = template.description || "";
      next.groups = template.groups || ["Templates/Operating systems"];
      next.items = (template.items || []).map((i) => {
        const id = zabbixUuid();
        return { ...structuredClone(i), id, uuid: id };
      });
      next.triggers = (template.triggers || []).map((t) => {
        const id = zabbixUuid();
        return { ...structuredClone(t), id, uuid: id };
      });
      next.macros = (template.macros || []).map((m) => ({ ...structuredClone(m), id: `macro-${zabbixUuid().slice(0, 12)}` }));
      next.discovery_rules = (template.discovery_rules || []).map((r) => {
        const id = zabbixUuid();
        return { ...structuredClone(r), id, uuid: id };
      });
      setTemplate(next, { autoLayout: true });
      toast(`${template.title} carregado (${next.items.length} itens)`);
    });
    el.appendChild(item);
  }
}

function renderRecipes(recipes) {
  const el = document.getElementById("examples-list");
  el.innerHTML = "";
  for (const recipe of recipes) {
    const row = document.createElement("div");
    row.className = "saved-item";
    row.innerHTML = `<span class="recipe-title">${escapeHtml(recipe.title)}</span><button type="button" class="merge-btn" title="Adicionar ao template atual">+ Mesclar</button>`;
    row.querySelector(".merge-btn").addEventListener("click", (e) => {
      e.stopPropagation();
      mergeRecipeIntoCurrent(recipe);
    });
    row.addEventListener("click", () => {
      const next = blankTemplate();
      next.name = recipe.title;
      next.template = recipe.title;
      next.description = recipe.description || "";
      next.groups = ["Templates/Custom"];
      setTemplate(next, { autoLayout: false });
      mergeRecipeIntoCurrent(recipe);
    });
    el.appendChild(row);
  }
}

function renderSaved() {
  const el = document.getElementById("saved-list");
  el.innerHTML = "";
  if (!state.saved.length) {
    el.innerHTML = `<p class="empty-hint">Nenhum template salvo ainda.</p>`;
    return;
  }
  for (const tpl of state.saved) {
    const item = document.createElement("div");
    item.className = "saved-item" + (tpl.id === state.template.id ? " active" : "");
    const star = tpl.is_favorite ? "★ " : "";
    item.textContent = `${star}${tpl.name || "(sem nome)"} · v${tpl.version || "7.0"}`;
    item.addEventListener("click", async () => {
      try {
        const data = await api(`/templates/${tpl.id}`);
        setTemplate(data.template, { autoLayout: false });
        toast("Template carregado do banco");
      } catch (err) {
        toast(err.message, true);
      }
    });
    el.appendChild(item);
  }
}

async function loadSaved() {
  try {
    const data = await api("/templates");
    state.saved = data.templates || [];
    renderSaved();
  } catch (err) {
    toast(err.message, true);
  }
}

function syncThemeIcon() {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  document.getElementById("theme-icon-moon")?.classList.toggle("hidden", isDark);
  document.getElementById("theme-icon-sun")?.classList.toggle("hidden", !isDark);
  const btn = document.getElementById("theme-toggle");
  if (btn) btn.title = isDark ? "Mudar para modo claro" : "Mudar para modo escuro";
}

function toggleTheme() {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  if (isDark) {
    document.documentElement.removeAttribute("data-theme");
    try { localStorage.setItem("tcz_theme", "light"); } catch {}
  } else {
    document.documentElement.setAttribute("data-theme", "dark");
    try { localStorage.setItem("tcz_theme", "dark"); } catch {}
  }
  syncThemeIcon();
}

function performUndo() {
  if (!undoTemplate()) return;
  syncMetaInputs();
  renderAll();
  toast("Alteração desfeita");
}

function performRedo() {
  if (!redoTemplate()) return;
  syncMetaInputs();
  renderAll();
  toast("Alteração refeita");
}

function wireEvents() {
  syncThemeIcon();
  document.getElementById("theme-toggle")?.addEventListener("click", toggleTheme);
  document.getElementById("undo-btn")?.addEventListener("click", performUndo);
  document.getElementById("redo-btn")?.addEventListener("click", performRedo);
  document.addEventListener("keydown", (e) => {
    if (e.target.matches("input, textarea, select")) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !e.shiftKey) {
      e.preventDefault();
      performUndo();
    } else if ((e.ctrlKey || e.metaKey) && (e.key.toLowerCase() === "y" || (e.key.toLowerCase() === "z" && e.shiftKey))) {
      e.preventDefault();
      performRedo();
    }
  });
  document.getElementById("tpl-name").addEventListener("input", (e) => {
    state.template.name = e.target.value;
    state.template.template = e.target.value;
    scheduleAdvancedPreview();
  });
  document.getElementById("tpl-description").addEventListener("input", (e) => {
    state.template.description = e.target.value;
    scheduleAdvancedPreview();
  });
  document.getElementById("tpl-version").addEventListener("change", (e) => {
    state.template.version = e.target.value;
    loadDocsForVersion(e.target.value);
    scheduleAdvancedPreview();
  });
  document.getElementById("tpl-groups").addEventListener("input", (e) => {
    state.template.groups = e.target.value.split(",").map((s) => s.trim()).filter(Boolean);
    scheduleAdvancedPreview();
  });

  // 3-mode switcher
  document.querySelectorAll("[data-mode]").forEach((btn) => {
    btn.addEventListener("click", () => setMode(btn.dataset.mode));
  });

  // Guided filters & search
  document.querySelectorAll("[data-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.guidedFilter = btn.dataset.filter;
      document.querySelectorAll("[data-filter]").forEach((b) => b.classList.toggle("active", b === btn));
      renderGuidedList("guided-list");
    });
  });
  document.getElementById("guided-search")?.addEventListener("input", (e) => {
    state.guidedSearch = e.target.value;
    renderGuidedList("guided-list");
  });

  // Palette buttons
  document.querySelectorAll(".palette-item").forEach((el) => {
    el.addEventListener("click", () => addBlock(el.dataset.type));
  });

  // Topbar actions
  document.getElementById("new-template").addEventListener("click", () => {
    setTemplate(blankTemplate(), { autoLayout: false });
    document.getElementById("lint-panel").classList.add("hidden");
    toast("Novo template iniciado");
  });
  document.getElementById("save-template").addEventListener("click", saveTemplate);
  document.getElementById("lint-template-btn").addEventListener("click", runLint);
  document.getElementById("harden-all-btn")?.addEventListener("click", runHardenAllFromUi);
  document.getElementById("close-lint").addEventListener("click", () => document.getElementById("lint-panel").classList.add("hidden"));

  // Docs drawer
  document.getElementById("docs-btn").addEventListener("click", () => openDocsDrawer());
  document.getElementById("close-docs-drawer").addEventListener("click", closeDocsDrawer);

  // Import modal
  document.getElementById("import-template-btn").addEventListener("click", () => document.getElementById("import-modal").classList.remove("hidden"));
  document.getElementById("close-import-modal").addEventListener("click", () => document.getElementById("import-modal").classList.add("hidden"));
  document.getElementById("cancel-import").addEventListener("click", () => document.getElementById("import-modal").classList.add("hidden"));
  document.getElementById("confirm-import").addEventListener("click", handleImport);
  document.getElementById("import-file").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (file) document.getElementById("import-text").value = await file.text();
  });

  // Advanced preview controls
  document.getElementById("adv-preview-format")?.addEventListener("change", refreshAdvancedLivePreview);
  document.getElementById("adv-copy-preview")?.addEventListener("click", async () => {
    await navigator.clipboard.writeText(document.getElementById("adv-preview-code")?.textContent || "");
    toast("Código copiado!");
  });

  // Export menu
  const exportMenu = document.getElementById("export-menu");
  document.getElementById("export-menu-btn").addEventListener("click", (e) => {
    e.stopPropagation();
    exportMenu.classList.toggle("hidden");
  });
  document.querySelectorAll("[data-export]").forEach((btn) =>
    btn.addEventListener("click", () => {
      exportMenu.classList.add("hidden");
      downloadExport(btn.dataset.export);
    })
  );
  document.getElementById("export-direct-zabbix-btn")?.addEventListener("click", () => {
    exportMenu.classList.add("hidden");
    openZabbixModal();
  });
  document.getElementById("export-gitops-btn")?.addEventListener("click", async () => {
    exportMenu.classList.add("hidden");
    const tid = state.template.id;
    if (!state.saved.some((t) => t.id === tid)) {
      toast("Salve o template primeiro antes de exportar para gitops_templates/", true);
      return;
    }
    try {
      const res = await api(`/templates/${tid}/export-gitops?version=${encodeURIComponent(state.template.version)}`, {
        method: "POST",
      });
      toast(`Exportado para ${res.path} (Zabbix ${res.version})`);
    } catch (err) {
      toast(err.message, true);
    }
  });
  document.addEventListener("click", () => exportMenu.classList.add("hidden"));
}

async function loadAuthSession() {
  try {
    const me = await api("/auth/me");
    const pill = document.getElementById("user-pill");
    const label = document.getElementById("user-pill-label");
    const logoutForm = document.getElementById("logout-form");
    const csrfInput = document.getElementById("logout-csrf");
    if (!pill || !label) return;
    const role = (me.user?.roles || []).includes("admin")
      ? "admin"
      : (me.user?.roles || [])[0] || "viewer";
    label.textContent = `${me.user?.username || "local-dev"} (${role})`;
    pill.classList.remove("hidden");
    if (me.auth_mode === "enforced" && logoutForm) {
      logoutForm.classList.remove("hidden");
      if (csrfInput) csrfInput.value = getCookie("csrftoken");
    }
  } catch {}
}

async function boot() {
  initBlockEditor(editorCallbacks);
  initZabbixModal({
    toast,
    syncMeta: readMetaInputs,
    onPullTemplate: (tpl, lint) => {
      setTemplate(tpl, { autoLayout: true });
      if (lint) renderLintReport(lint);
    },
  });
  initStage4Modals({
    toast,
    syncMeta: readMetaInputs,
    onReloadSaved: loadSaved,
    onLoadTemplate: (tpl, opts = {}) => {
      setTemplate(tpl, { autoLayout: opts.autoLayout ?? true });
      if (opts.lint) renderLintReport(opts.lint);
    },
  });
  initSimulatorModal({ toast });
  initStage8Modals({
    toast,
    syncMeta: readMetaInputs,
    onReloadSaved: loadSaved,
    onLoadTemplate: (tpl, opts = {}) => {
      setTemplate(tpl, { autoLayout: opts.autoLayout ?? true, resetHistory: opts.resetHistory ?? true });
      if (opts.lint) renderLintReport(opts.lint);
    },
  });
  wireEvents();
  await loadAuthSession();
  await loadCatalogs();
  await loadSaved();
  setMode("block");
}

boot().catch((err) => toast(err.message, true));
