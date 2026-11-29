/**
 * Context-aware Inspector for all 3 modes:
 * - In Block & Guided Visual modes: Guided Trigger Builder in plain Portuguese,
 *   1-click "{$}" macro extraction, hysteresis toggle, workload-window exclusion,
 *   step-by-step preprocessing editor, and contextual official Zabbix doc triggers (`?`).
 * - In Advanced mode: direct Zabbix expression & field editing.
 */

import { api, escapeHtml, zabbixUuid } from "./api.js";
import { addMetricFromResource } from "./block_editor.js";
import { openDocsDrawer } from "./docs_drawer.js";
import { ensureMacro, extractItemKeysFromExpression, findNode, getBoundItemsForTrigger, nodeKind, renameItemKeyReferences, state } from "./state.js";

function docBtn(topicId, title = "Ver documentação oficial") {
  return `<button type="button" class="doc-help-btn" data-open-doc="${escapeHtml(topicId)}" title="${escapeHtml(title)}">?</button>`;
}

function field(labelText, name, value, opts = {}) {
  const { type = "text", options = null, placeholder = "", docTopic = "", extraHtml = "" } = opts;
  const id = `f-${name.replace(/[^a-z0-9]/gi, "_")}`;
  const help = docTopic ? docBtn(docTopic) : "";

  if (type === "checkbox") {
    return `<div class="field inline">
      <label for="${id}" class="label-row"><span>${escapeHtml(labelText)}</span>${help}</label>
      <input id="${id}" data-field="${name}" type="checkbox" ${value ? "checked" : ""} />
    </div>`;
  }

  let control;
  if (type === "select") {
    control = `<select id="${id}" data-field="${name}">${options
      .map((o) => {
        const val = typeof o === "object" ? o.value : o;
        const lbl = typeof o === "object" ? o.label : o;
        return `<option value="${escapeHtml(val)}" ${val === value ? "selected" : ""}>${escapeHtml(lbl)}</option>`;
      })
      .join("")}</select>`;
  } else if (type === "textarea") {
    control = `<textarea id="${id}" data-field="${name}" rows="3" placeholder="${escapeHtml(placeholder)}">${escapeHtml(value)}</textarea>`;
  } else {
    control = `<input id="${id}" data-field="${name}" type="${type}" value="${escapeHtml(value)}" placeholder="${escapeHtml(placeholder)}" />`;
  }

  return `<div class="field">
    <label for="${id}" class="label-row"><span>${escapeHtml(labelText)}</span>${help}</label>
    <div class="input-with-extra">${control}${extraHtml}</div>
  </div>`;
}

function defaultGuidedMeta(trigger) {
  const boundItems = getBoundItemsForTrigger(trigger);
  const exprKeys = extractItemKeysFromExpression(trigger.expression || "");
  const detectedKey = boundItems[0]?.key_ || exprKeys[0] || state.template.items[0]?.key_ || "";

  if (trigger.builder_meta && typeof trigger.builder_meta === "object") {
    return {
      item_key: trigger.builder_meta.item_key || detectedKey,
      mode: trigger.builder_meta.mode || "sustained_above",
      threshold: trigger.builder_meta.threshold ?? "90",
      duration: trigger.builder_meta.duration || "30m",
      hysteresis_enabled: Boolean(trigger.builder_meta.hysteresis_enabled),
      recovery_threshold: trigger.builder_meta.recovery_threshold ?? "75",
      recovery_duration: trigger.builder_meta.recovery_duration || "10m",
      exclude_window_enabled: Boolean(trigger.builder_meta.exclude_window_enabled),
      exclude_start: trigger.builder_meta.exclude_start || "01:00",
      exclude_end: trigger.builder_meta.exclude_end || "05:00",
      manual_close: Boolean(trigger.manual_close),
    };
  }
  return {
    item_key: detectedKey,
    mode: "sustained_above",
    threshold: "90",
    duration: "30m",
    hysteresis_enabled: trigger.recovery_mode === "recovery_expression",
    recovery_threshold: "75",
    recovery_duration: "10m",
    exclude_window_enabled: false,
    exclude_start: "01:00",
    exclude_end: "05:00",
    manual_close: Boolean(trigger.manual_close),
  };
}

export function renderInspector(callbacks) {
  const form = document.getElementById("inspector-form");
  const empty = document.getElementById("inspector-empty");
  if (!form || !empty) return;

  const node = state.selectedId ? findNode(state.selectedId) : null;
  if (!node) {
    form.classList.add("hidden");
    empty.classList.remove("hidden");
    return;
  }

  form.classList.remove("hidden");
  empty.classList.add("hidden");
  const kind = nodeKind(node.id);
  const isAdvanced = state.mode === "advanced";

  if (kind === "resource") {
    renderResourceInspector(form, node, callbacks);
    return;
  }
  if (kind === "trigger" && !isAdvanced) {
    renderGuidedTriggerInspector(form, node, callbacks);
    return;
  }
  if (kind === "item") {
    renderItemInspector(form, node, isAdvanced, callbacks);
    return;
  }
  if (kind === "trigger" && isAdvanced) {
    renderAdvancedTriggerInspector(form, node, callbacks);
    return;
  }
  if (kind === "lld") {
    renderLldInspector(form, node, callbacks);
    return;
  }
  renderMacroInspector(form, node, callbacks);
}

function wireDocButtons(container) {
  container.querySelectorAll("[data-open-doc]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      openDocsDrawer(btn.dataset.openDoc);
    });
  });
}

function renderResourceInspector(form, node, callbacks) {
  const def = state.blockCatalog?.resources?.find((r) => r.id === node.resource_kind);
  const metrics = def?.metrics || [];
  form.innerHTML = `
    <div class="inspector-head">
      <h2>RECURSO ${def?.doc_topic ? docBtn(def.doc_topic) : ""}</h2>
    </div>
    <p class="muted"><strong>${escapeHtml(node.name)}</strong> — ${escapeHtml(node.subtitle || "")}</p>
    <p class="muted">Clique em uma métrica compatível abaixo para adicioná-la já conectada no canvas:</p>
    <div class="quick-metric-list">
      ${metrics
        .map(
          (m) => `<button type="button" class="quick-metric-btn" data-add-metric="${escapeHtml(m.id)}">
            <strong>${escapeHtml(m.name)}</strong>
            <span>${escapeHtml(m.type)} · ${escapeHtml(m.key_)}</span>
          </button>`
        )
        .join("")}
    </div>
    <div class="form-actions">
      <button type="button" class="btn danger" id="delete-node">Remover recurso</button>
    </div>
  `;
  wireDocButtons(form);
  form.querySelectorAll("[data-add-metric]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const m = metrics.find((x) => x.id === btn.dataset.addMetric);
      if (m) addMetricFromResource(node.id, m);
    });
  });
  form.querySelector("#delete-node").addEventListener("click", () => callbacks.onRemove?.(node.id));
}

function renderItemInspector(form, node, isAdvanced, callbacks) {
  const preproc = Array.isArray(node.preprocessing) ? node.preprocessing : [];
  const transformations = state.blockCatalog?.transformations || [];

  let html = `<div class="inspector-head"><h2>MÉTRICA / ITEM ${docBtn("zabbix_agent")}</h2></div>`;
  html += field("Nome amigável", "name", node.name);
  html += field("Chave Zabbix (key_)", "key_", node.key_, { docTopic: "zabbix_agent" });
  html += field("Tipo de Coleta", "type", node.type, {
    type: "select",
    docTopic: node.type === "HTTP agent" ? "http_agent" : node.type === "SNMP agent" ? "snmp_agent" : "zabbix_agent",
    options: [
      "Zabbix agent",
      "Zabbix agent (active)",
      "Simple check",
      "SNMP agent",
      "SNMP trap",
      "HTTP agent",
      "Dependent item",
      "Calculated",
      "Script",
      "External check",
      "Zabbix trapper",
      "Zabbix internal",
      "ODBC",
      "Browser",
    ],
  });

  if (node.type === "SNMP agent") {
    html += field("SNMP OID", "snmp_oid", node.snmp_oid, { placeholder: "1.3.6.1.2.1.1.3.0", docTopic: "snmp_agent" });
  }
  if (node.type === "Dependent item") {
    const masterOpts = [
      { value: "", label: "— Selecione o item master —" },
      ...state.template.items
        .filter((i) => i.id !== node.id)
        .map((i) => ({ value: i.key_, label: `${i.name} (${i.key_})` })),
    ];
    html += field("Item Master", "master_item_key", node.master_item_key || "", {
      type: "select",
      options: masterOpts,
      docTopic: "http_agent",
    });
  }
  if (node.type === "HTTP agent") {
    html += field("URL HTTP/HTTPS", "http.url", node.http?.url || "", { placeholder: "{$API.HEALTH.URL}", docTopic: "http_agent" });
    html += field("Método HTTP", "http.request_method", node.http?.request_method || "GET", {
      type: "select",
      options: ["GET", "POST", "PUT", "HEAD"],
    });
  }

  html += field("Tipo de valor", "value_type", node.value_type, {
    type: "select",
    options: [
      { value: "float", label: "Numérico decimal (float)" },
      { value: "unsigned", label: "Numérico inteiro (unsigned)" },
      { value: "character", label: "Texto curto (character)" },
      { value: "text", label: "Texto longo / JSON (text)" },
      { value: "log", label: "Log / Evento (log)" },
    ],
  });
  html += field("Intervalo de coleta", "interval", node.interval, { placeholder: "1m (ou 0 para dependente)" });
  html += field("Unidade", "units", node.units, { placeholder: "%, B, bps, °C, uptime" });
  if (isAdvanced) {
    html += field("History", "history", node.history, { placeholder: "30d" });
    html += field("Trends", "trends", node.trends, { placeholder: "365d" });
    html += field("Timeout (Zabbix 7.0)", "timeout", node.timeout || "", { placeholder: "ex.: 10s" });
  }
  html += field("Descrição operacional", "description", node.description, { type: "textarea" });

  // Preprocessing visual list
  html += `<div class="subcard">
    <div class="label-row"><strong>Transformações (Preprocessing)</strong>${docBtn("preprocessing")}</div>
    <div id="preproc-list">
      ${
        preproc.length
          ? preproc
              .map(
                (p, idx) => `<div class="preproc-row">
                  <span class="tiny-tag">${escapeHtml(p.type)}</span>
                  <input type="text" data-preproc-param="${idx}" value="${escapeHtml((p.parameters || [])[0] || "")}" placeholder="Parâmetro" />
                  <button type="button" class="btn ghost sm" data-preproc-del="${idx}">×</button>
                </div>`
              )
              .join("")
          : `<p class="muted small">Nenhuma transformação aplicada.</p>`
      }
    </div>
    <div class="preproc-add">
      <select id="preproc-add-type">
        <option value="">+ Adicionar transformação…</option>
        ${transformations.map((t) => `<option value="${escapeHtml(t.type)}">${escapeHtml(t.label)}</option>`).join("")}
      </select>
    </div>
  </div>`;

  html += field("Ativo", "enabled", node.enabled, { type: "checkbox" });
  html += `<div class="form-actions"><button type="button" class="btn danger" id="delete-node">Excluir</button><button type="button" class="btn" id="duplicate-node">Duplicar</button><button type="submit" class="btn primary">Aplicar</button></div>`;
  form.innerHTML = html;
  wireDocButtons(form);

  form.querySelectorAll("[data-field]").forEach((input) => {
    const ev = input.tagName === "SELECT" || input.type === "checkbox" ? "change" : "input";
    input.addEventListener(ev, () => {
      const k = input.dataset.field;
      const val = input.type === "checkbox" ? input.checked : input.value;
      if (k === "key_") {
        const oldKey = node.key_;
        node.key_ = val;
        renameItemKeyReferences(oldKey, val);
      } else if (k.startsWith("http.")) {
        node.http = { ...(node.http || {}), [k.slice(5)]: val };
      } else {
        node[k] = val;
      }
      callbacks.onChange?.({ keepInspector: k !== "type" });
    });
  });

  form.querySelectorAll("[data-preproc-param]").forEach((inp) => {
    inp.addEventListener("input", () => {
      const idx = Number(inp.dataset.preprocParam);
      if (node.preprocessing[idx]) {
        node.preprocessing[idx].parameters = inp.value ? [inp.value] : [];
        callbacks.onChange?.({ keepInspector: true });
      }
    });
  });

  form.querySelectorAll("[data-preproc-del]").forEach((btn) => {
    btn.addEventListener("click", () => {
      node.preprocessing.splice(Number(btn.dataset.preprocDel), 1);
      callbacks.onChange?.();
    });
  });

  form.querySelector("#preproc-add-type")?.addEventListener("change", (e) => {
    const stype = e.target.value;
    if (!stype) return;
    if (!Array.isArray(node.preprocessing)) node.preprocessing = [];
    const def = transformations.find((t) => t.type === stype);
    node.preprocessing.push({ type: stype, parameters: def?.placeholder ? [def.placeholder] : [] });
    callbacks.onChange?.();
  });

  form.querySelector("#delete-node").addEventListener("click", () => callbacks.onRemove?.(node.id));
  form.querySelector("#duplicate-node")?.addEventListener("click", () => callbacks.onDuplicate?.(node.id));
  form.onsubmit = (e) => {
    e.preventDefault();
    callbacks.toast?.("Item atualizado");
  };
}

function renderGuidedTriggerInspector(form, node, callbacks) {
  const meta = defaultGuidedMeta(node);
  const modes = state.blockCatalog?.condition_modes || [];
  const activeMode = modes.find((m) => m.id === meta.mode) || modes[0];
  const itemOptions = state.template.items.map((i) => ({ value: i.key_, label: `${i.name} (${i.key_})` }));
  if (meta.item_key && !itemOptions.some((o) => o.value === meta.item_key)) {
    itemOptions.unshift({ value: meta.item_key, label: `${meta.item_key} (chave atual)` });
  }

  const boundItems = getBoundItemsForTrigger(node);
  let html = `<div class="inspector-head">
    <h2>TRIGGER GUIADA ${docBtn("sustained_duration")}</h2>
    <button type="button" class="btn ghost sm" id="switch-to-advanced">Ver expressão crua</button>
  </div>`;
  if (!boundItems.length) {
    html += `<div class="binding-banner unbound">⚠ Esta trigger ainda não está amarrada a uma métrica existente do template. Selecione a métrica abaixo para vincular.</div>`;
  } else {
    html += `<div class="binding-banner bound">🔗 Amarrada à métrica: <strong>${escapeHtml(boundItems.map((i) => i.name).join(" + "))}</strong></div>`;
  }

  html += field("Título do alerta", "trig_name", node.name);
  html += field("Severidade", "trig_priority", node.priority, {
    type: "select",
    options: [
      { value: "information", label: "Information (Informativo)" },
      { value: "warning", label: "Warning (Atenção)" },
      { value: "average", label: "Average (Médio)" },
      { value: "high", label: "High (Alto)" },
      { value: "disaster", label: "Disaster (Crítico)" },
      { value: "not classified", label: "Not classified" },
    ],
  });

  html += `<div class="subcard guided-card">
    <div class="label-row"><strong>Regra em Linguagem Operacional</strong>${docBtn("trigger_functions")}</div>`;

  html += field("Métrica monitorada", "g_item_key", meta.item_key, {
    type: "select",
    options: itemOptions.length ? itemOptions : [{ value: "", label: "Adicione um item primeiro" }],
  });

  html += field("Quando disparar", "g_mode", meta.mode, {
    type: "select",
    options: modes.map((m) => ({ value: m.id, label: m.label })),
  });

  if (activeMode?.needs_threshold !== false) {
    html += field("Limiar de disparo", "g_threshold", meta.threshold, {
      placeholder: "90 ou {$CPU.UTIL.CRIT}",
      docTopic: "user_macros",
      extraHtml: `<button type="button" class="btn sm macro-extract-btn" id="extract-threshold-macro" title="Extrair para Macro {$...}">{$}</button>`,
    });
  }

  if (activeMode?.needs_duration !== false) {
    html += field("Duração sustentada (ignora picos)", "g_duration", meta.duration, {
      placeholder: "30m, 2h ou {$CPU.UTIL.DURATION}",
      docTopic: "sustained_duration",
      extraHtml: `<button type="button" class="btn sm macro-extract-btn" id="extract-duration-macro" title="Extrair duração para Macro {$...}">{$}</button>`,
    });
  }

  if (activeMode?.supports_hysteresis) {
    html += field("Ativar Histerese (evitar abre/fecha)", "g_hysteresis", meta.hysteresis_enabled, {
      type: "checkbox",
      docTopic: "hysteresis",
    });
    if (meta.hysteresis_enabled) {
      html += `<div class="two-cols">
        ${field("Só normalizar quando", "g_rec_threshold", meta.recovery_threshold, { placeholder: "75 ou {$...RECOVERY}" })}
        ${field("Por quanto tempo", "g_rec_duration", meta.recovery_duration, { placeholder: "10m" })}
      </div>`;
    }
  }

  html += field("Ignorar janela de backup / workload", "g_exclude_window", meta.exclude_window_enabled, {
    type: "checkbox",
    docTopic: "maintenance_window",
  });
  if (meta.exclude_window_enabled) {
    html += `<div class="two-cols">
      ${field("Início (HH:MM)", "g_exclude_start", meta.exclude_start, { placeholder: "01:00" })}
      ${field("Fim (HH:MM)", "g_exclude_end", meta.exclude_end, { placeholder: "05:00" })}
    </div>`;
  }

  html += field("Permitir fechamento manual", "g_manual_close", Boolean(node.manual_close), {
    type: "checkbox",
    docTopic: "unexpected_reboot",
  });

  html += `<div id="guided-human-summary" class="human-summary">Calculando resumo…</div>
    <div class="expr-preview-box">
      <div class="muted small">Expressão Zabbix gerada automaticamente:</div>
      <code id="guided-expr-preview">${escapeHtml(node.expression)}</code>
      ${
        node.recovery_mode === "recovery_expression" && node.recovery_expression
          ? `<div class="muted small" style="margin-top:6px;">Recuperação (histerese):</div><code id="guided-rec-preview">${escapeHtml(node.recovery_expression)}</code>`
          : ""
      }
    </div>
  </div>`;

  html += field("Descrição operacional / Runbook", "trig_description", node.description, { type: "textarea" });
  html += `<div class="form-actions"><button type="button" class="btn danger" id="delete-node">Excluir</button><button type="button" class="btn" id="simulate-trigger">Simular</button><button type="button" class="btn" id="duplicate-node">Duplicar</button><button type="submit" class="btn primary">Aplicar regra</button></div>`;
  form.innerHTML = html;
  wireDocButtons(form);

  async function recompileFromForm({ rerenderInspector = false } = {}) {
    const nextMeta = {
      item_key: form.querySelector('[data-field="g_item_key"]')?.value || meta.item_key,
      item_name: state.template.items.find((i) => i.key_ === (form.querySelector('[data-field="g_item_key"]')?.value || meta.item_key))?.name || "",
      mode: form.querySelector('[data-field="g_mode"]')?.value || meta.mode,
      threshold: form.querySelector('[data-field="g_threshold"]')?.value ?? meta.threshold,
      duration: form.querySelector('[data-field="g_duration"]')?.value ?? meta.duration,
      hysteresis_enabled: form.querySelector('[data-field="g_hysteresis"]')?.checked ?? meta.hysteresis_enabled,
      recovery_threshold: form.querySelector('[data-field="g_rec_threshold"]')?.value ?? meta.recovery_threshold,
      recovery_duration: form.querySelector('[data-field="g_rec_duration"]')?.value ?? meta.recovery_duration,
      exclude_window_enabled: form.querySelector('[data-field="g_exclude_window"]')?.checked ?? meta.exclude_window_enabled,
      exclude_start: form.querySelector('[data-field="g_exclude_start"]')?.value ?? meta.exclude_start,
      exclude_end: form.querySelector('[data-field="g_exclude_end"]')?.value ?? meta.exclude_end,
      manual_close: form.querySelector('[data-field="g_manual_close"]')?.checked ?? Boolean(node.manual_close),
    };

    node.builder_meta = nextMeta;
    node.manual_close = nextMeta.manual_close;
    if (!nextMeta.item_key) return;

    try {
      const compiled = await api("/triggers/compile", {
        method: "POST",
        body: JSON.stringify({ builder_meta: nextMeta }),
      });
      node.expression = compiled.expression;
      node.recovery_mode = compiled.recovery_mode;
      node.recovery_expression = compiled.recovery_expression;
      node.opdata = compiled.opdata;
      node.manual_close = compiled.manual_close;
      node.builder_meta = compiled.builder_meta;

      const sumEl = form.querySelector("#guided-human-summary");
      if (sumEl) sumEl.textContent = compiled.human_summary;
      const expEl = form.querySelector("#guided-expr-preview");
      if (expEl) expEl.textContent = compiled.expression;
      callbacks.onChange?.({ keepInspector: !rerenderInspector });
    } catch (err) {
      const sumEl = form.querySelector("#guided-human-summary");
      if (sumEl) sumEl.textContent = err.message;
    }
  }

  // Initial summary sync if we have an item
  if (meta.item_key && !node.builder_meta) {
    api("/triggers/infer", { method: "POST", body: JSON.stringify(node) })
      .then((res) => {
        if (res.builder_meta) {
          node.builder_meta = res.builder_meta;
          renderGuidedTriggerInspector(form, node, callbacks);
        }
      })
      .catch(() => {});
  } else if (meta.item_key) {
    api("/triggers/compile", { method: "POST", body: JSON.stringify({ builder_meta: meta }) })
      .then((compiled) => {
        const sumEl = form.querySelector("#guided-human-summary");
        if (sumEl) sumEl.textContent = compiled.human_summary;
      })
      .catch(() => {});
  }

  form.querySelector('[data-field="trig_name"]')?.addEventListener("input", (e) => {
    node.name = e.target.value;
    callbacks.onChange?.({ keepInspector: true });
  });
  form.querySelector('[data-field="trig_priority"]')?.addEventListener("change", (e) => {
    node.priority = e.target.value;
    callbacks.onChange?.({ keepInspector: true });
  });
  form.querySelector('[data-field="trig_description"]')?.addEventListener("input", (e) => {
    node.description = e.target.value;
  });

  ["g_item_key", "g_mode", "g_hysteresis", "g_exclude_window"].forEach((f) => {
    form.querySelector(`[data-field="${f}"]`)?.addEventListener("change", () => recompileFromForm({ rerenderInspector: true }));
  });
  ["g_threshold", "g_duration", "g_rec_threshold", "g_rec_duration", "g_exclude_start", "g_exclude_end", "g_manual_close"].forEach((f) => {
    const el = form.querySelector(`[data-field="${f}"]`);
    el?.addEventListener(el.type === "checkbox" ? "change" : "input", () => recompileFromForm({ rerenderInspector: false }));
  });

  form.querySelector("#extract-threshold-macro")?.addEventListener("click", () => {
    const curVal = form.querySelector('[data-field="g_threshold"]')?.value || "90";
    if (curVal.startsWith("{$")) return;
    const prefix = (meta.item_key || "METRIC").toUpperCase().replace(/[^A-Z0-9]+/g, ".").replace(/^\.+|\.+$/g, "").slice(0, 18) || "METRIC";
    const macroName = `{$${prefix}.CRIT}`;
    ensureMacro(macroName, curVal, `Limiar crítico de ${node.name}`);
    form.querySelector('[data-field="g_threshold"]').value = macroName;
    recompileFromForm({ rerenderInspector: true });
    callbacks.toast?.(`Macro ${macroName} criada e aplicada!`);
  });

  form.querySelector("#extract-duration-macro")?.addEventListener("click", () => {
    const curVal = form.querySelector('[data-field="g_duration"]')?.value || "30m";
    if (curVal.startsWith("{$")) return;
    const prefix = (meta.item_key || "METRIC").toUpperCase().replace(/[^A-Z0-9]+/g, ".").replace(/^\.+|\.+$/g, "").slice(0, 18) || "METRIC";
    const macroName = `{$${prefix}.DURATION}`;
    ensureMacro(macroName, curVal, `Janela sustentada de ${node.name}`);
    form.querySelector('[data-field="g_duration"]').value = macroName;
    recompileFromForm({ rerenderInspector: true });
    callbacks.toast?.(`Macro ${macroName} criada e aplicada!`);
  });

  form.querySelector("#switch-to-advanced")?.addEventListener("click", () => callbacks.onSwitchMode?.("advanced"));
  form.querySelector("#simulate-trigger")?.addEventListener("click", () => callbacks.onSimulate?.(node.id));
  form.querySelector("#delete-node").addEventListener("click", () => callbacks.onRemove?.(node.id));
  form.querySelector("#duplicate-node")?.addEventListener("click", () => callbacks.onDuplicate?.(node.id));
  form.onsubmit = (e) => {
    e.preventDefault();
    recompileFromForm({ rerenderInspector: false });
    callbacks.toast?.("Regra aplicada ao template");
  };
}

function renderAdvancedTriggerInspector(form, node, callbacks) {
  let html = `<div class="inspector-head"><h2>TRIGGER (MODO AVANÇADO) ${docBtn("trigger_functions")}</h2></div>`;
  html += field("Nome", "name", node.name);
  html += field("Expressão de Problema", "expression", node.expression, { type: "textarea", docTopic: "trigger_functions" });
  html += field("Modo de Recuperação", "recovery_mode", node.recovery_mode || "expression", {
    type: "select",
    docTopic: "hysteresis",
    options: ["expression", "recovery_expression", "none"],
  });
  if ((node.recovery_mode || "expression") === "recovery_expression") {
    html += field("Expressão de Recuperação (Histerese)", "recovery_expression", node.recovery_expression || "", {
      type: "textarea",
      docTopic: "hysteresis",
    });
  }
  html += field("Prioridade", "priority", node.priority, {
    type: "select",
    options: ["not classified", "information", "warning", "average", "high", "disaster"],
  });
  html += field("Dados Operacionais (opdata)", "opdata", node.opdata || "");
  html += field("Descrição", "description", node.description, { type: "textarea" });
  html += field("Permitir fechamento manual", "manual_close", Boolean(node.manual_close), { type: "checkbox" });
  html += field("Ativo", "enabled", node.enabled, { type: "checkbox" });
  html += `<div class="form-actions"><button type="button" class="btn danger" id="delete-node">Excluir</button><button type="button" class="btn" id="simulate-trigger">Simular</button><button type="button" class="btn" id="duplicate-node">Duplicar</button><button type="submit" class="btn primary">Aplicar</button></div>`;

  form.innerHTML = html;
  wireDocButtons(form);
  form.querySelectorAll("[data-field]").forEach((input) => {
    const ev = input.tagName === "SELECT" || input.type === "checkbox" ? "change" : "input";
    input.addEventListener(ev, () => {
      const k = input.dataset.field;
      node[k] = input.type === "checkbox" ? input.checked : input.value;
      callbacks.onChange?.({ keepInspector: k !== "recovery_mode" });
    });
  });
  form.querySelector("#simulate-trigger")?.addEventListener("click", () => callbacks.onSimulate?.(node.id));
  form.querySelector("#delete-node").addEventListener("click", () => callbacks.onRemove?.(node.id));
  form.querySelector("#duplicate-node")?.addEventListener("click", () => callbacks.onDuplicate?.(node.id));
  form.onsubmit = (e) => {
    e.preventDefault();
    callbacks.toast?.("Expressão avançada aplicada");
  };
}

function renderLldInspector(form, node, callbacks) {
  if (!node.filter || typeof node.filter !== "object") {
    node.filter = { evaltype: "AND_OR", formula: "", conditions: [] };
  }
  if (!Array.isArray(node.filter.conditions)) node.filter.conditions = [];
  if (!Array.isArray(node.item_prototypes)) node.item_prototypes = [];
  if (!Array.isArray(node.trigger_prototypes)) node.trigger_prototypes = [];

  let html = `<div class="inspector-head"><h2>REGRA LLD (DESCOBERTA) ${docBtn("lld_overview")}</h2></div>`;
  html += field("Nome da Regra LLD", "name", node.name);
  html += field("Chave LLD", "key_", node.key_, { docTopic: "lld_overview", placeholder: "vfs.fs.discovery ou vfs.dev.discovery" });
  html += field("Tipo de Coleta", "type", node.type || "Zabbix agent", {
    type: "select",
    options: ["Zabbix agent", "Zabbix agent (active)", "SNMP agent", "Dependent item", "HTTP agent", "Simple check", "Script"],
  });
  if (node.type === "SNMP agent") {
    html += field("SNMP OID / discovery[...]", "snmp_oid", node.snmp_oid || "", { docTopic: "snmp_agent" });
  }
  if (node.type === "Dependent item") {
    html += field("Chave do Item Master", "master_item_key", node.master_item_key || "");
  }
  html += `<div class="two-cols">
    ${field("Intervalo", "interval", node.interval, { placeholder: "1h" })}
    ${field("Lifetime (manter perdidos)", "lifetime", node.lifetime, { placeholder: "7d ou 30d" })}
  </div>`;
  html += field("Enabled lifetime (Zabbix 7.0)", "enabled_lifetime", node.enabled_lifetime || "", { placeholder: "Opcional (ex.: 1d)" });
  html += field("Descrição", "description", node.description, { type: "textarea" });

  // LLD Filters visual editor
  html += `<div class="subcard">
    <div class="label-row">
      <strong>Filtros LLD (${node.filter.conditions.length})</strong>
      <button type="button" class="btn sm" id="lld-add-filter">+ Filtro</button>
    </div>
    ${field("Lógica dos filtros", "filter.evaltype", node.filter.evaltype || "AND_OR", {
      type: "select",
      options: [
        { value: "AND_OR", label: "AND/OR (padrão Zabbix)" },
        { value: "AND", label: "AND (todos)" },
        { value: "OR", label: "OR (qualquer)" },
      ],
    })}
    <div id="lld-filters-list">
      ${
        node.filter.conditions.length
          ? node.filter.conditions
              .map(
                (c, idx) => `<div class="lld-sub-row">
                  <div class="two-cols">
                    <input type="text" data-flt-macro="${idx}" value="${escapeHtml(c.macro)}" placeholder="{#DEVNAME}" />
                    <select data-flt-op="${idx}">
                      ${["MATCHES_REGEX", "NOT_MATCHES_REGEX", "EXISTS", "NOT_EXISTS"]
                        .map((op) => `<option value="${op}" ${c.operator === op ? "selected" : ""}>${op}</option>`)
                        .join("")}
                    </select>
                  </div>
                  <div class="input-with-extra" style="margin-top:4px;">
                    <input type="text" data-flt-val="${idx}" value="${escapeHtml(c.value)}" placeholder="Regex ou {$MACRO}" />
                    <button type="button" class="btn ghost sm" data-flt-del="${idx}">×</button>
                  </div>
                </div>`
              )
              .join("")
          : `<p class="muted small">Sem filtros — todos os itens descobertos serão criados.</p>`
      }
    </div>
  </div>`;

  // Item Prototypes visual editor
  html += `<div class="subcard">
    <div class="label-row">
      <strong>Protótipos de Item (${node.item_prototypes.length})</strong>
      <button type="button" class="btn sm" id="lld-add-item-proto">+ Protótipo Item</button>
    </div>
    <div id="lld-item-protos-list">
      ${
        node.item_prototypes.length
          ? node.item_prototypes
              .map(
                (p, idx) => `<div class="lld-sub-row">
                  <div class="input-with-extra">
                    <input type="text" data-ip-name="${idx}" value="${escapeHtml(p.name)}" placeholder="Nome com {#MACRO}" />
                    <button type="button" class="btn ghost sm" data-ip-del="${idx}">×</button>
                  </div>
                  <input type="text" style="margin-top:4px;" data-ip-key="${idx}" value="${escapeHtml(p.key_)}" placeholder="chave[{#MACRO}]" />
                  <div class="two-cols" style="margin-top:4px;">
                    <input type="text" data-ip-interval="${idx}" value="${escapeHtml(p.interval || "1m")}" placeholder="1m" />
                    <input type="text" data-ip-units="${idx}" value="${escapeHtml(p.units || "")}" placeholder="Unidade (%, B, ops/s)" />
                  </div>
                </div>`
              )
              .join("")
          : `<p class="muted small">Nenhum protótipo de item.</p>`
      }
    </div>
  </div>`;

  // Trigger Prototypes visual editor
  html += `<div class="subcard">
    <div class="label-row">
      <strong>Protótipos de Trigger (${node.trigger_prototypes.length})</strong>
      <button type="button" class="btn sm" id="lld-add-trig-proto">+ Protótipo Trigger</button>
    </div>
    <div id="lld-trig-protos-list">
      ${
        node.trigger_prototypes.length
          ? node.trigger_prototypes
              .map(
                (tp, idx) => `<div class="lld-sub-row">
                  <div class="input-with-extra">
                    <input type="text" data-tp-name="${idx}" value="${escapeHtml(tp.name)}" placeholder="Nome da trigger com {#MACRO}" />
                    <button type="button" class="btn ghost sm" data-tp-del="${idx}">×</button>
                  </div>
                  <input type="text" style="margin-top:4px;" data-tp-expr="${idx}" value="${escapeHtml(tp.expression)}" placeholder="min(/TEMPLATE/chave[{#MACRO}],15m)>85" />
                  <div class="two-cols" style="margin-top:4px;">
                    <select data-tp-prio="${idx}">
                      ${["information", "warning", "average", "high", "disaster"]
                        .map((pr) => `<option value="${pr}" ${tp.priority === pr ? "selected" : ""}>${pr}</option>`)
                        .join("")}
                    </select>
                    <input type="text" data-tp-rec="${idx}" value="${escapeHtml(tp.recovery_expression || "")}" placeholder="Histerese (opcional)" />
                  </div>
                </div>`
              )
              .join("")
          : `<p class="muted small">Nenhum protótipo de trigger.</p>`
      }
    </div>
  </div>`;

  html += field("Ativo", "enabled", node.enabled, { type: "checkbox" });
  html += `<div class="form-actions"><button type="button" class="btn danger" id="delete-node">Excluir</button><button type="button" class="btn" id="duplicate-node">Duplicar</button><button type="submit" class="btn primary">Aplicar LLD</button></div>`;

  form.innerHTML = html;
  wireDocButtons(form);

  form.querySelectorAll("[data-field]").forEach((input) => {
    const ev = input.tagName === "SELECT" || input.type === "checkbox" ? "change" : "input";
    input.addEventListener(ev, () => {
      const k = input.dataset.field;
      const val = input.type === "checkbox" ? input.checked : input.value;
      if (k === "filter.evaltype") {
        node.filter.evaltype = val;
      } else {
        node[k] = val;
      }
      callbacks.onChange?.({ keepInspector: k !== "type" });
    });
  });

  // Wire filter controls
  form.querySelector("#lld-add-filter")?.addEventListener("click", () => {
    const idx = node.filter.conditions.length;
    node.filter.conditions.push({
      macro: "{#NAME}",
      operator: "NOT_MATCHES_REGEX",
      value: "^(loop|tmp).*$",
      formulaid: String.fromCharCode(65 + (idx % 26)),
    });
    callbacks.onChange?.();
  });
  form.querySelectorAll("[data-flt-macro]").forEach((el) =>
    el.addEventListener("input", () => {
      node.filter.conditions[Number(el.dataset.fltMacro)].macro = el.value;
    })
  );
  form.querySelectorAll("[data-flt-op]").forEach((el) =>
    el.addEventListener("change", () => {
      node.filter.conditions[Number(el.dataset.fltOp)].operator = el.value;
    })
  );
  form.querySelectorAll("[data-flt-val]").forEach((el) =>
    el.addEventListener("input", () => {
      node.filter.conditions[Number(el.dataset.fltVal)].value = el.value;
    })
  );
  form.querySelectorAll("[data-flt-del]").forEach((el) =>
    el.addEventListener("click", () => {
      node.filter.conditions.splice(Number(el.dataset.fltDel), 1);
      callbacks.onChange?.();
    })
  );

  // Wire item prototypes
  form.querySelector("#lld-add-item-proto")?.addEventListener("click", () => {
    const id = zabbixUuid();
    node.item_prototypes.push({
      id,
      uuid: id,
      name: "{#NAME}: Nova métrica",
      key_: `custom.lld.metric[{#NAME},${id.slice(0, 4)}]`,
      type: node.type || "Zabbix agent",
      value_type: "float",
      interval: "1m",
      units: "",
      history: "30d",
      trends: "365d",
      enabled: true,
    });
    callbacks.onChange?.();
  });
  form.querySelectorAll("[data-ip-name]").forEach((el) =>
    el.addEventListener("input", () => {
      node.item_prototypes[Number(el.dataset.ipName)].name = el.value;
    })
  );
  form.querySelectorAll("[data-ip-key]").forEach((el) =>
    el.addEventListener("input", () => {
      node.item_prototypes[Number(el.dataset.ipKey)].key_ = el.value;
    })
  );
  form.querySelectorAll("[data-ip-interval]").forEach((el) =>
    el.addEventListener("input", () => {
      node.item_prototypes[Number(el.dataset.ipInterval)].interval = el.value;
    })
  );
  form.querySelectorAll("[data-ip-units]").forEach((el) =>
    el.addEventListener("input", () => {
      node.item_prototypes[Number(el.dataset.ipUnits)].units = el.value;
    })
  );
  form.querySelectorAll("[data-ip-del]").forEach((el) =>
    el.addEventListener("click", () => {
      node.item_prototypes.splice(Number(el.dataset.ipDel), 1);
      callbacks.onChange?.();
    })
  );

  // Wire trigger prototypes
  form.querySelector("#lld-add-trig-proto")?.addEventListener("click", () => {
    const id = zabbixUuid();
    const firstProtoKey = node.item_prototypes[0]?.key_ || "custom.lld.metric[{#NAME}]";
    node.trigger_prototypes.push({
      id,
      uuid: id,
      name: "{#NAME}: Alerta sustentado",
      expression: `min(/TEMPLATE/${firstProtoKey},15m)>85`,
      recovery_mode: "expression",
      recovery_expression: "",
      priority: "high",
      enabled: true,
    });
    callbacks.onChange?.();
  });
  form.querySelectorAll("[data-tp-name]").forEach((el) =>
    el.addEventListener("input", () => {
      node.trigger_prototypes[Number(el.dataset.tpName)].name = el.value;
    })
  );
  form.querySelectorAll("[data-tp-expr]").forEach((el) =>
    el.addEventListener("input", () => {
      node.trigger_prototypes[Number(el.dataset.tpExpr)].expression = el.value;
    })
  );
  form.querySelectorAll("[data-tp-prio]").forEach((el) =>
    el.addEventListener("change", () => {
      node.trigger_prototypes[Number(el.dataset.tpPrio)].priority = el.value;
    })
  );
  form.querySelectorAll("[data-tp-rec]").forEach((el) =>
    el.addEventListener("input", () => {
      const tp = node.trigger_prototypes[Number(el.dataset.tpRec)];
      tp.recovery_expression = el.value.trim();
      tp.recovery_mode = tp.recovery_expression ? "recovery_expression" : "expression";
    })
  );
  form.querySelectorAll("[data-tp-del]").forEach((el) =>
    el.addEventListener("click", () => {
      node.trigger_prototypes.splice(Number(el.dataset.tpDel), 1);
      callbacks.onChange?.();
    })
  );

  form.querySelector("#delete-node").addEventListener("click", () => callbacks.onRemove?.(node.id));
  form.querySelector("#duplicate-node")?.addEventListener("click", () => callbacks.onDuplicate?.(node.id));
  form.onsubmit = (e) => {
    e.preventDefault();
    callbacks.onChange?.({ keepInspector: true });
    callbacks.toast?.("Regra LLD atualizada");
  };
}

function renderMacroInspector(form, node, callbacks) {
  let html = `<div class="inspector-head"><h2>MACRO ${docBtn("user_macros")}</h2></div>`;
  html += field("Nome da Macro", "macro", node.macro, { placeholder: "{$CPU.UTIL.CRIT}", docTopic: "user_macros" });
  html += field("Valor padrão", "value", node.value);
  html += field("Tipo", "type", node.type || "text", {
    type: "select",
    options: [
      { value: "text", label: "Texto normal (TEXT)" },
      { value: "secret", label: "Segredo (SECRET_TEXT — oculto no YAML)" },
      { value: "vault", label: "Cofre (VAULT)" },
    ],
  });
  html += field("Descrição", "description", node.description, { type: "textarea" });
  html += `<div class="form-actions"><button type="button" class="btn danger" id="delete-node">Excluir</button><button type="button" class="btn" id="duplicate-node">Duplicar</button><button type="submit" class="btn primary">Aplicar</button></div>`;

  form.innerHTML = html;
  wireDocButtons(form);
  form.querySelectorAll("[data-field]").forEach((input) => {
    const ev = input.tagName === "SELECT" ? "change" : "input";
    input.addEventListener(ev, () => {
      node[input.dataset.field] = input.value;
      callbacks.onChange?.({ keepInspector: true });
    });
  });
  form.querySelector("#delete-node").addEventListener("click", () => callbacks.onRemove?.(node.id));
  form.querySelector("#duplicate-node")?.addEventListener("click", () => callbacks.onDuplicate?.(node.id));
  form.onsubmit = (e) => {
    e.preventDefault();
    callbacks.toast?.("Macro atualizada");
  };
}
