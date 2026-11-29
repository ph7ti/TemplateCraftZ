import { zabbixUuid } from "./api.js";

export function blankTemplate() {
  const id = zabbixUuid();
  return {
    schema_version: 1,
    id,
    uuid: id,
    name: "",
    template: "",
    description: "",
    version: "7.0",
    groups: ["Templates/Custom"],
    tags: [],
    items: [],
    triggers: [],
    macros: [],
    discovery_rules: [],
    flow_layout: { nodes: {}, edges: [], resources: [], viewport: { x: 0, y: 0, zoom: 1 } },
    updated_at: "",
  };
}

export function normalizeTemplateClient(t) {
  const base = blankTemplate();
  const fl = t.flow_layout && typeof t.flow_layout === "object" ? t.flow_layout : {};
  return {
    ...base,
    ...t,
    groups: Array.isArray(t.groups) ? t.groups : base.groups,
    tags: Array.isArray(t.tags) ? t.tags : [],
    items: Array.isArray(t.items) ? t.items : [],
    triggers: Array.isArray(t.triggers) ? t.triggers : [],
    macros: Array.isArray(t.macros) ? t.macros : [],
    discovery_rules: Array.isArray(t.discovery_rules) ? t.discovery_rules : [],
    flow_layout: {
      nodes: fl.nodes && typeof fl.nodes === "object" ? fl.nodes : {},
      edges: Array.isArray(fl.edges) ? fl.edges : [],
      resources: Array.isArray(fl.resources) ? fl.resources : [],
      viewport: fl.viewport && typeof fl.viewport === "object" ? fl.viewport : { x: 0, y: 0, zoom: 1 },
    },
  };
}

export const state = {
  template: blankTemplate(),
  mode: "block", // "block" | "guided" | "advanced"
  selectedId: null,
  guidedFilter: "all",
  guidedSearch: "",
  saved: [],
  blockCatalog: null,
  lldPresets: [],
  environments: [],
  docs: [],
  lintReport: null,
  historyPast: [],
  historyFuture: [],
};

const MAX_HISTORY = 40;

export function pushHistorySnapshot() {
  const snap = JSON.stringify(state.template);
  const last = state.historyPast[state.historyPast.length - 1];
  if (last === snap) return;
  state.historyPast.push(snap);
  if (state.historyPast.length > MAX_HISTORY) state.historyPast.shift();
  state.historyFuture = [];
}

export function clearHistory() {
  state.historyPast = [];
  state.historyFuture = [];
}

export function canUndo() {
  return state.historyPast.length > 0;
}

export function canRedo() {
  return state.historyFuture.length > 0;
}

export function undoTemplate() {
  if (!state.historyPast.length) return false;
  state.historyFuture.push(JSON.stringify(state.template));
  const prev = state.historyPast.pop();
  state.template = normalizeTemplateClient(JSON.parse(prev));
  return true;
}

export function redoTemplate() {
  if (!state.historyFuture.length) return false;
  state.historyPast.push(JSON.stringify(state.template));
  const next = state.historyFuture.pop();
  state.template = normalizeTemplateClient(JSON.parse(next));
  return true;
}

export function duplicateNodeById(id) {
  const kind = nodeKind(id);
  const orig = findNode(id);
  if (!orig || !kind || kind === "resource") return null;

  pushHistorySnapshot();
  const copy = structuredClone(orig);
  const newId = kind === "macro" ? `macro-${zabbixUuid().slice(0, 12)}` : zabbixUuid();
  copy.id = newId;
  if (kind !== "macro") copy.uuid = newId;

  if (kind === "item") {
    copy.name = `${orig.name} (cópia)`;
    const baseKey = orig.key_;
    let candidate = baseKey.includes("[") ? baseKey.replace(/\]$/, ",copy]") : `${baseKey}.copy`;
    const existing = new Set(state.template.items.map((i) => i.key_));
    let n = 2;
    while (existing.has(candidate)) {
      candidate = baseKey.includes("[") ? baseKey.replace(/\]$/, `,copy${n}]`) : `${baseKey}.copy${n}`;
      n += 1;
    }
    copy.key_ = candidate;
    state.template.items.push(copy);
  } else if (kind === "trigger") {
    copy.name = `${orig.name} (cópia)`;
    state.template.triggers.push(copy);
  } else if (kind === "macro") {
    const inner = orig.macro.slice(2, -1);
    let candidate = `{$${inner}_COPY}`;
    const existing = new Set(state.template.macros.map((m) => m.macro));
    let n = 2;
    while (existing.has(candidate)) {
      candidate = `{$${inner}_COPY_${n}}`;
      n += 1;
    }
    copy.macro = candidate;
    state.template.macros.push(copy);
  } else if (kind === "lld") {
    copy.name = `${orig.name} (cópia)`;
    copy.key_ = `${orig.key_}.copy.${newId.slice(0, 4)}`;
    copy.item_prototypes = (copy.item_prototypes || []).map((ip) => {
      const pid = zabbixUuid();
      return { ...ip, id: pid, uuid: pid };
    });
    copy.trigger_prototypes = (copy.trigger_prototypes || []).map((tp) => {
      const tid = zabbixUuid();
      return { ...tp, id: tid, uuid: tid };
    });
    state.template.discovery_rules.push(copy);
  }

  const origPos = state.template.flow_layout.nodes[id];
  if (origPos) {
    state.template.flow_layout.nodes[newId] = { x: origPos.x + 28, y: origPos.y + 38 };
  }
  state.selectedId = newId;
  return copy;
}

export function findNode(id) {
  if (!id) return null;
  const tpl = state.template;
  return (
    (tpl.flow_layout.resources || []).find((r) => r.id === id) ||
    tpl.items.find((i) => i.id === id) ||
    tpl.triggers.find((t) => t.id === id) ||
    tpl.macros.find((m) => m.id === id) ||
    tpl.discovery_rules.find((r) => r.id === id) ||
    null
  );
}

export function nodeKind(id) {
  if (!id) return null;
  const tpl = state.template;
  if ((tpl.flow_layout.resources || []).some((r) => r.id === id)) return "resource";
  if (tpl.items.some((i) => i.id === id)) return "item";
  if (tpl.triggers.some((t) => t.id === id)) return "trigger";
  if (tpl.macros.some((m) => m.id === id)) return "macro";
  if (tpl.discovery_rules.some((r) => r.id === id)) return "lld";
  return null;
}

export function getMetricPortType(item) {
  if (!item) return "metric:numeric";
  if (item.value_type === "log") return "metric:log";
  if (item.value_type === "text" || item.value_type === "character") return "metric:text";
  return "metric:numeric";
}

export function inferResourceKindForItem(item) {
  const key = (item.key_ || "").toLowerCase();
  const type = item.type || "";
  if (type === "HTTP agent" || key.startsWith("web.") || key.includes("http") || key.includes("api")) return "http_api";
  if (type === "SNMP agent" || key.includes("snmp") || key.includes("sensor") || key.includes("icmpping")) return "snmp_device";
  if (key.includes("perf_counter") || key.includes("eventlog") || key.includes("wmi.") || key.includes("service.info") || key.includes("c:")) return "windows";
  if (type === "External check" || type === "Script" || type === "Zabbix trapper") return "custom_script";
  return "linux";
}

export function ensureMacro(name, value, description = "") {
  const existing = state.template.macros.find((m) => m.macro === name);
  if (existing) return existing;
  const macro = {
    id: `macro-${zabbixUuid().slice(0, 12)}`,
    macro: name,
    value: String(value ?? ""),
    type: "text",
    description,
  };
  state.template.macros.push(macro);
  return macro;
}

/**
 * Exact Zabbix 6.0+ expression parser: extracts item keys from `/Host/key[...]`
 * respecting nested brackets `[...]` and double quotes `"..."`.
 * Prevents false matches like `system.cpu.util` matching `system.cpu.util[,iowait]`.
 */
export function extractItemKeysFromExpression(expression) {
  const keys = [];
  if (!expression) return keys;
  const text = String(expression);
  const n = text.length;
  let i = 0;

  while (i < n) {
    if (text[i] === "/" && (i === 0 || "(, \t\n".includes(text[i - 1]))) {
      const secondSlash = text.indexOf("/", i + 1);
      if (secondSlash === -1) {
        i += 1;
        continue;
      }
      const hostPart = text.slice(i + 1, secondSlash);
      if (!hostPart || /[\n\r()]/.test(hostPart)) {
        i += 1;
        continue;
      }
      let j = secondSlash + 1;
      let inQuotes = false;
      let escaped = false;
      let depth = 0;
      while (j < n) {
        const ch = text[j];
        if (escaped) {
          escaped = false;
          j += 1;
          continue;
        }
        if (ch === "\\" && inQuotes) {
          escaped = true;
          j += 1;
          continue;
        }
        if (ch === '"') {
          inQuotes = !inQuotes;
          j += 1;
          continue;
        }
        if (!inQuotes) {
          if (ch === "[") {
            depth += 1;
          } else if (ch === "]") {
            if (depth === 0) break;
            depth -= 1;
          } else if (depth === 0 && ",) \t\n<>!=+-*".includes(ch)) {
            break;
          }
        }
        j += 1;
      }
      const keyPart = text.slice(secondSlash + 1, j).trim();
      if (keyPart && !keys.includes(keyPart)) keys.push(keyPart);
      i = j;
      continue;
    }
    i += 1;
  }
  return keys;
}

export function getBoundItemsForTrigger(trigger) {
  if (!trigger) return [];
  const keys = [
    ...extractItemKeysFromExpression(trigger.expression || ""),
    ...extractItemKeysFromExpression(trigger.recovery_expression || ""),
  ];
  const uniqueKeys = [...new Set(keys)];
  const itemByKey = new Map(state.template.items.map((i) => [i.key_, i]));
  return uniqueKeys.map((k) => itemByKey.get(k)).filter(Boolean);
}

export function renameItemKeyReferences(oldKey, newKey) {
  if (!oldKey || !newKey || oldKey === newKey) return;
  const escapedOld = oldKey.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const refRe = new RegExp(`(/[^/]+/)${escapedOld}(?=[,)\\s<>!=+\\-*]|$)`, "g");

  for (const item of state.template.items) {
    if (item.master_item_key === oldKey) {
      item.master_item_key = newKey;
    }
  }
  for (const trig of state.template.triggers) {
    if (trig.expression) trig.expression = trig.expression.replace(refRe, `$1${newKey}`);
    if (trig.recovery_expression) trig.recovery_expression = trig.recovery_expression.replace(refRe, `$1${newKey}`);
    if (trig.builder_meta && trig.builder_meta.item_key === oldKey) {
      trig.builder_meta.item_key = newKey;
    }
  }
}

/**
 * Automatically generates clean Node-RED/n8n column positions and inferred edges
 * when a template is loaded, imported, or when the user clicks "Auto-organizar".
 */
export function autoLayoutFlow({ force = false } = {}) {
  const tpl = state.template;
  const fl = tpl.flow_layout;
  if (!fl.nodes) fl.nodes = {};
  if (!Array.isArray(fl.resources)) fl.resources = [];
  if (!Array.isArray(fl.edges)) fl.edges = [];

  // Ensure at least one Resource node matching existing items
  if (tpl.items.length > 0 && (force || fl.resources.length === 0)) {
    const resourceKinds = [...new Set(tpl.items.map(inferResourceKindForItem))];
    const existingByKind = new Map(fl.resources.map((r) => [r.resource_kind, r]));
    const nextResources = [];
    for (const rk of resourceKinds) {
      if (existingByKind.has(rk)) {
        nextResources.push(existingByKind.get(rk));
      } else {
        const def = state.blockCatalog?.resources?.find((r) => r.id === rk);
        nextResources.push({
          id: `res-${rk}-${zabbixUuid().slice(0, 6)}`,
          resource_kind: rk,
          name: def?.label || rk,
          subtitle: def?.subtitle || "Fonte de coleta",
          color: def?.color || "#2563eb",
        });
      }
    }
    fl.resources = nextResources;
  }

  const colX = { resource: 36, item: 310, trigger: 650, macro: 310 };
  const rowGap = 112;

  fl.resources.forEach((res, idx) => {
    if (force || !fl.nodes[res.id]) {
      fl.nodes[res.id] = { x: colX.resource, y: 40 + idx * 140 };
    }
  });

  tpl.items.forEach((item, idx) => {
    if (force || !fl.nodes[item.id]) {
      fl.nodes[item.id] = { x: colX.item, y: 40 + idx * rowGap };
    }
  });

  tpl.triggers.forEach((trig, idx) => {
    if (force || !fl.nodes[trig.id]) {
      fl.nodes[trig.id] = { x: colX.trigger, y: 40 + idx * 124 };
    }
  });

  const macroStartY = Math.max(40 + tpl.items.length * rowGap + 24, 340);
  tpl.discovery_rules.forEach((rule, idx) => {
    if (force || !fl.nodes[rule.id]) {
      fl.nodes[rule.id] = { x: colX.trigger, y: Math.max(40 + tpl.triggers.length * 124 + 24, 180) + idx * 124 };
    }
  });

  tpl.macros.forEach((macro, idx) => {
    if (force || !fl.nodes[macro.id]) {
      fl.nodes[macro.id] = { x: colX.macro + (idx % 2) * 260, y: macroStartY + Math.floor(idx / 2) * 96 };
    }
  });

  // Rebuild inferred edges cleanly from semantic references (Resource->Item, Item->Item master, Item->Trigger, Macro->Item/Trigger)
  const edges = [];
  const resByKind = new Map(fl.resources.map((r) => [r.resource_kind, r.id]));
  const itemByKey = new Map(tpl.items.map((i) => [i.key_, i.id]));

  for (const item of tpl.items) {
    if (item.type === "Dependent item" && item.master_item_key && itemByKey.has(item.master_item_key)) {
      edges.push({ from: itemByKey.get(item.master_item_key), to: item.id, kind: "dependent" });
    } else {
      const rk = inferResourceKindForItem(item);
      const resId = resByKind.get(rk) || fl.resources[0]?.id;
      if (resId) edges.push({ from: resId, to: item.id, kind: "resource" });
    }
    const itemText = `${item.key_} ${item.snmp_oid || ""} ${item.http?.url || ""}`;
    for (const macro of tpl.macros) {
      if (itemText.includes(macro.macro)) {
        edges.push({ from: macro.id, to: item.id, kind: "macro" });
      }
    }
  }

  for (const trig of tpl.triggers) {
    const exprText = `${trig.expression || ""} ${trig.recovery_expression || ""}`;
    const referencedKeys = [
      ...extractItemKeysFromExpression(trig.expression || ""),
      ...extractItemKeysFromExpression(trig.recovery_expression || ""),
    ];
    for (const refKey of new Set(referencedKeys)) {
      const targetItemId = itemByKey.get(refKey);
      if (targetItemId) {
        edges.push({ from: targetItemId, to: trig.id, kind: "metric" });
      }
    }
    for (const macro of tpl.macros) {
      if (exprText.includes(macro.macro)) {
        edges.push({ from: macro.id, to: trig.id, kind: "macro" });
      }
    }
  }

  for (const rule of tpl.discovery_rules) {
    const rk = inferResourceKindForItem(rule);
    const resId = resByKind.get(rk) || fl.resources[0]?.id;
    if (resId) edges.push({ from: resId, to: rule.id, kind: "resource" });
    const ruleText = JSON.stringify(rule);
    for (const macro of tpl.macros) {
      if (ruleText.includes(macro.macro)) {
        edges.push({ from: macro.id, to: rule.id, kind: "macro" });
      }
    }
  }

  fl.edges = edges;
}
