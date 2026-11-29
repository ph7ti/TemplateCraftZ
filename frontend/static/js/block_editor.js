/**
 * Node-RED / n8n-style Block Mode Editor.
 *
 * Features:
 * - Draggable typed nodes (Resource, Metric/Item, Condition/Alert Trigger, Macro)
 * - SVG Bezier wires with strict typed-port compatibility checks
 * - Context quick-add right on Resource nodes ("+ Métrica compatível") & Metric nodes ("+ Alerta")
 * - Zoom, pan and 1-click auto-layout
 * - 100% live sync with canonical template IR
 */

import { escapeHtml, zabbixUuid } from "./api.js";
import { autoLayoutFlow, findNode, getBoundItemsForTrigger, getMetricPortType, nodeKind, state } from "./state.js";

let connectingFrom = null; // { nodeId, portType, startX, startY }
let draggingNode = null; // { nodeId, offsetX, offsetY }
let panning = null; // { startX, startY, origX, origY }
let minimapDragging = false;
let minimapTransform = null;
let searchMatches = [];
let searchIndex = 0;
let callbacks = {};

function closeDropWireMenu() {
  const menu = document.getElementById("block-drop-menu");
  if (menu) menu.classList.add("hidden");
}

function panToNode(nodeId) {
  const stage = document.getElementById("block-stage");
  const pos = state.template.flow_layout.nodes?.[nodeId];
  if (!stage || !pos) return;
  const vp = state.template.flow_layout.viewport || { x: 0, y: 0, zoom: 1 };
  const zoom = vp.zoom || 1;
  vp.x = Math.round(stage.clientWidth / 2 - (pos.x + 125) * zoom);
  vp.y = Math.round(stage.clientHeight / 2 - (pos.y + 48) * zoom);
  applyViewportTransform();
}

function applyBlockSearch(jump = true) {
  const input = document.getElementById("block-search");
  const countEl = document.getElementById("block-search-count");
  const nextBtn = document.getElementById("block-search-next");
  const q = (input?.value || "").trim().toLowerCase();
  const nodeEls = Array.from(document.querySelectorAll(".flow-node"));

  searchMatches = [];
  nodeEls.forEach((el) => {
    el.classList.remove("search-match", "search-dim", "search-active");
    if (!q) return;
    const text = el.textContent.toLowerCase();
    if (text.includes(q)) {
      el.classList.add("search-match");
      searchMatches.push(el.dataset.id);
    } else {
      el.classList.add("search-dim");
    }
  });

  if (!q) {
    if (countEl) countEl.textContent = "";
    nextBtn?.classList.add("hidden");
    return;
  }
  if (!searchMatches.length) {
    if (countEl) countEl.textContent = "0";
    nextBtn?.classList.add("hidden");
    return;
  }
  if (searchIndex >= searchMatches.length) searchIndex = 0;
  const activeId = searchMatches[searchIndex];
  const activeEl = document.querySelector(`.flow-node[data-id="${activeId}"]`);
  activeEl?.classList.add("search-active");
  if (countEl) countEl.textContent = `${searchIndex + 1}/${searchMatches.length}`;
  nextBtn?.classList.toggle("hidden", searchMatches.length <= 1);
  if (jump) panToNode(activeId);
}

function addDependentFromMetric(masterItemId, pos = null) {
  const master = state.template.items.find((i) => i.id === masterItemId);
  if (!master) return;
  const basePos = pos || state.template.flow_layout.nodes[masterItemId] || { x: 310, y: 40 };
  const id = zabbixUuid();
  const dep = {
    id,
    uuid: id,
    name: `${master.name} (Dependente)`,
    key_: `${master.key_}.dep.${id.slice(0, 4)}`,
    type: "Dependent item",
    value_type: "float",
    interval: "0",
    units: "",
    history: "30d",
    trends: "365d",
    description: `Item dependente extraído de ${master.key_}`,
    snmp_oid: "",
    master_item_key: master.key_,
    http: {},
    preprocessing: [{ type: "JSONPATH", parameters: ["$.value"] }],
    tags: [],
    enabled: true,
  };
  state.template.items.push(dep);
  state.template.flow_layout.nodes[id] = { x: Math.max(20, Math.round(basePos.x)), y: Math.max(20, Math.round(basePos.y)) };
  state.template.flow_layout.edges.push({ from: masterItemId, to: id, kind: "dependent" });
  state.selectedId = id;
  callbacks.onChange?.();
  callbacks.toast?.(`Item dependente conectado a "${master.name}"`);
}

function openDropWireMenu(fromInfo, clientX, clientY) {
  const stage = document.getElementById("block-stage");
  const menu = document.getElementById("block-drop-menu");
  if (!stage || !menu) return;
  const stageRect = stage.getBoundingClientRect();
  if (clientX < stageRect.left || clientX > stageRect.right || clientY < stageRect.top || clientY > stageRect.bottom) {
    return;
  }

  const vp = state.template.flow_layout.viewport || { x: 0, y: 0, zoom: 1 };
  const zoom = vp.zoom || 1;
  const dropPos = {
    x: Math.max(20, Math.round((clientX - stageRect.left - (vp.x || 0)) / zoom)),
    y: Math.max(20, Math.round((clientY - stageRect.top - (vp.y || 0)) / zoom - 24)),
  };

  const fromNode = findNode(fromInfo.nodeId);
  const fromKind = nodeKind(fromInfo.nodeId);
  if (!fromNode) return;

  const actions = [];
  if (fromKind === "item") {
    actions.push({
      label: "+ Alerta Sustentado Anti-Fadiga",
      hint: "min(..., 30m) + histerese",
      run: () => addTriggerFromMetric(fromInfo.nodeId, { pos: dropPos, preset: "sustained" }),
    });
    actions.push({
      label: "+ Alerta Sem Dados (nodata)",
      hint: "nodata(..., 15m)=1",
      run: () => addTriggerFromMetric(fromInfo.nodeId, { pos: dropPos, preset: "nodata" }),
    });
    actions.push({
      label: "+ Item Dependente (JSONPath)",
      hint: "Extrai sub-métrica sem nova coleta",
      run: () => addDependentFromMetric(fromInfo.nodeId, dropPos),
    });
  } else if (fromKind === "resource") {
    const resDef = state.blockCatalog?.resources?.find((r) => r.id === fromNode.resource_kind);
    const existingKeys = new Set(state.template.items.map((i) => i.key_));
    const available = (resDef?.metrics || []).filter((m) => !existingKeys.has(m.key_));
    available.slice(0, 6).forEach((m) => {
      actions.push({
        label: `+ ${m.name}`,
        hint: m.key_,
        run: () => addMetricFromResource(fromInfo.nodeId, m, dropPos),
      });
    });
  }

  if (!actions.length) return;

  menu.innerHTML = `<div class="drop-wire-head">Criar e conectar aqui:</div>` +
    actions
      .map(
        (a, idx) => `
      <button type="button" class="drop-wire-opt" data-opt-idx="${idx}">
        <strong>${escapeHtml(a.label)}</strong>
        <span class="muted small">${escapeHtml(a.hint)}</span>
      </button>`
      )
      .join("");

  const relLeft = Math.min(stage.clientWidth - 240, Math.max(8, clientX - stageRect.left + 6));
  const relTop = Math.min(stage.clientHeight - 190, Math.max(8, clientY - stageRect.top + 6));
  menu.style.left = `${relLeft}px`;
  menu.style.top = `${relTop}px`;
  menu.classList.remove("hidden");

  menu.querySelectorAll("[data-opt-idx]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const idx = Number(btn.dataset.optIdx);
      closeDropWireMenu();
      actions[idx]?.run();
    });
  });
}

function renderMinimap() {
  const wrap = document.getElementById("block-minimap");
  const svg = document.getElementById("block-minimap-svg");
  const stage = document.getElementById("block-stage");
  if (!wrap || !svg || !stage) return;

  const nodesMap = state.template.flow_layout.nodes || {};
  const entries = [];
  (state.template.flow_layout.resources || []).forEach((r) => entries.push({ id: r.id, color: "#0f766e" }));
  (state.template.items || []).forEach((i) => entries.push({ id: i.id, color: "#2563eb" }));
  (state.template.triggers || []).forEach((t) => entries.push({ id: t.id, color: "#dc2626" }));
  (state.template.discovery_rules || []).forEach((d) => entries.push({ id: d.id, color: "#7c3aed" }));
  (state.template.macros || []).forEach((m) => entries.push({ id: m.id, color: "#d97706" }));

  if (!entries.length) {
    wrap.classList.add("hidden");
    return;
  }
  wrap.classList.remove("hidden");

  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  entries.forEach((e) => {
    const p = nodesMap[e.id];
    if (!p) return;
    minX = Math.min(minX, p.x);
    minY = Math.min(minY, p.y);
    maxX = Math.max(maxX, p.x + 250);
    maxY = Math.max(maxY, p.y + 96);
  });
  if (!Number.isFinite(minX)) return;

  const pad = 60;
  minX -= pad;
  minY -= pad;
  maxX += pad;
  maxY += pad;
  const W = 176;
  const H = 112;
  const worldW = Math.max(300, maxX - minX);
  const worldH = Math.max(200, maxY - minY);
  const scale = Math.min(W / worldW, H / worldH);
  const offX = (W - worldW * scale) / 2;
  const offY = (H - worldH * scale) / 2;
  minimapTransform = { minX, minY, scale, offX, offY };

  let rects = "";
  entries.forEach((e) => {
    const p = nodesMap[e.id];
    if (!p) return;
    const rx = offX + (p.x - minX) * scale;
    const ry = offY + (p.y - minY) * scale;
    const rw = Math.max(6, 250 * scale);
    const rh = Math.max(4, 90 * scale);
    rects += `<rect x="${rx.toFixed(1)}" y="${ry.toFixed(1)}" width="${rw.toFixed(1)}" height="${rh.toFixed(1)}" rx="2" fill="${e.color}" opacity="0.85" />`;
  });

  // Current viewport box
  const vp = state.template.flow_layout.viewport || { x: 0, y: 0, zoom: 1 };
  const zoom = vp.zoom || 1;
  const viewWorldX = -(vp.x || 0) / zoom;
  const viewWorldY = -(vp.y || 0) / zoom;
  const viewWorldW = stage.clientWidth / zoom;
  const viewWorldH = stage.clientHeight / zoom;
  const vx = offX + (viewWorldX - minX) * scale;
  const vy = offY + (viewWorldY - minY) * scale;
  const vw = Math.max(12, viewWorldW * scale);
  const vh = Math.max(10, viewWorldH * scale);
  rects += `<rect x="${vx.toFixed(1)}" y="${vy.toFixed(1)}" width="${vw.toFixed(1)}" height="${vh.toFixed(1)}" class="minimap-vp" />`;

  svg.innerHTML = rects;
}

function panFromMinimapEvent(e) {
  const svg = document.getElementById("block-minimap-svg");
  const stage = document.getElementById("block-stage");
  if (!svg || !stage || !minimapTransform) return;
  const rect = svg.getBoundingClientRect();
  const mx = e.clientX - rect.left;
  const my = e.clientY - rect.top;
  const { minX, minY, scale, offX, offY } = minimapTransform;
  const worldX = minX + (mx - offX) / scale;
  const worldY = minY + (my - offY) / scale;
  const vp = state.template.flow_layout.viewport || { x: 0, y: 0, zoom: 1 };
  const zoom = vp.zoom || 1;
  vp.x = Math.round(stage.clientWidth / 2 - worldX * zoom);
  vp.y = Math.round(stage.clientHeight / 2 - worldY * zoom);
  applyViewportTransform();
}

export function initBlockEditor(cbs) {
  callbacks = cbs;
  const stage = document.getElementById("block-stage");
  if (!stage) return;

  // Allow panning from ANY empty canvas background (including #block-nodes & #block-empty)
  stage.addEventListener("pointerdown", (e) => {
    if (e.target.closest("#block-drop-menu") || e.target.closest("#block-minimap")) return;
    closeDropWireMenu();
    if (e.button !== 0 && e.button !== 1) return;
    if (!e.target.closest(".flow-node") && !e.target.closest(".flow-wire")) {
      const vp = state.template.flow_layout.viewport;
      panning = { startX: e.clientX, startY: e.clientY, origX: vp.x || 0, origY: vp.y || 0 };
      stage.classList.add("panning");
    }
  });

  // Minimap click & drag navigation
  const minimapEl = document.getElementById("block-minimap");
  minimapEl?.addEventListener("pointerdown", (e) => {
    e.stopPropagation();
    minimapDragging = true;
    panFromMinimapEvent(e);
  });

  // Block search controls
  const searchInput = document.getElementById("block-search");
  searchInput?.addEventListener("input", () => {
    searchIndex = 0;
    applyBlockSearch(true);
  });
  searchInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && searchMatches.length) {
      e.preventDefault();
      searchIndex = (searchIndex + 1) % searchMatches.length;
      applyBlockSearch(true);
    } else if (e.key === "Escape") {
      searchInput.value = "";
      applyBlockSearch(false);
    }
  });
  document.getElementById("block-search-next")?.addEventListener("click", () => {
    if (!searchMatches.length) return;
    searchIndex = (searchIndex + 1) % searchMatches.length;
    applyBlockSearch(true);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDropWireMenu();
  });

  // Wheel scroll to pan vertically/horizontally; Ctrl+wheel to zoom smoothly
  stage.addEventListener(
    "wheel",
    (e) => {
      e.preventDefault();
      const vp = state.template.flow_layout.viewport;
      if (e.ctrlKey || e.metaKey) {
        const delta = e.deltaY < 0 ? 0.1 : -0.1;
        vp.zoom = Math.max(0.4, Math.min(1.8, Number(((vp.zoom || 1) + delta).toFixed(2))));
      } else {
        vp.x = Math.round((vp.x || 0) - e.deltaX);
        vp.y = Math.round((vp.y || 0) - e.deltaY);
      }
      applyViewportTransform();
    },
    { passive: false }
  );

  window.addEventListener("pointermove", (e) => {
    const vp = state.template.flow_layout.viewport;
    const zoom = vp.zoom || 1;
    if (draggingNode) {
      const rect = stage.getBoundingClientRect();
      const x = Math.round((e.clientX - rect.left - (vp.x || 0)) / zoom - draggingNode.offsetX);
      const y = Math.round((e.clientY - rect.top - (vp.y || 0)) / zoom - draggingNode.offsetY);
      state.template.flow_layout.nodes[draggingNode.nodeId] = { x: Math.max(10, x), y: Math.max(10, y) };
      const el = document.querySelector(`.flow-node[data-id="${draggingNode.nodeId}"]`);
      if (el) {
        el.style.left = `${Math.max(10, x)}px`;
        el.style.top = `${Math.max(10, y)}px`;
      }
      renderEdgesSvg();
    } else if (connectingFrom) {
      const rect = stage.getBoundingClientRect();
      const x2 = (e.clientX - rect.left - (vp.x || 0)) / zoom;
      const y2 = (e.clientY - rect.top - (vp.y || 0)) / zoom;
      drawTempWire(connectingFrom.startX, connectingFrom.startY, x2, y2);
    } else if (minimapDragging) {
      panFromMinimapEvent(e);
    } else if (panning) {
      vp.x = Math.round(panning.origX + (e.clientX - panning.startX));
      vp.y = Math.round(panning.origY + (e.clientY - panning.startY));
      applyViewportTransform();
    }
  });

  window.addEventListener("pointerup", (e) => {
    draggingNode = null;
    minimapDragging = false;
    if (panning) {
      panning = null;
      stage.classList.remove("panning");
    }
    if (connectingFrom) {
      const fromInfo = connectingFrom;
      connectingFrom = null;
      removeTempWire();
      document.querySelectorAll(".port.compatible").forEach((p) => p.classList.remove("compatible"));
      // Drop wire in empty canvas space -> open n8n-style quick-create & connect menu
      if (!e.target?.closest?.(".flow-node")) {
        openDropWireMenu(fromInfo, e.clientX, e.clientY);
      }
    }
  });

  // Toolbar controls
  document.getElementById("block-auto-layout")?.addEventListener("click", () => {
    autoLayoutFlow({ force: true });
    state.template.flow_layout.viewport = { x: 0, y: 0, zoom: 1 };
    renderBlockEditor();
    callbacks.toast?.("Fluxo reorganizado");
  });

  document.getElementById("block-zoom-in")?.addEventListener("click", () => {
    const vp = state.template.flow_layout.viewport;
    vp.zoom = Math.min(1.6, Number(((vp.zoom || 1) + 0.15).toFixed(2)));
    applyViewportTransform();
  });

  document.getElementById("block-zoom-out")?.addEventListener("click", () => {
    const vp = state.template.flow_layout.viewport;
    vp.zoom = Math.max(0.55, Number(((vp.zoom || 1) - 0.15).toFixed(2)));
    applyViewportTransform();
  });

  document.getElementById("block-zoom-reset")?.addEventListener("click", () => {
    state.template.flow_layout.viewport = { x: 0, y: 0, zoom: 1 };
    applyViewportTransform();
  });

  document.getElementById("block-fit-view")?.addEventListener("click", fitAllBlocksInView);
}

export function fitAllBlocksInView() {
  const stage = document.getElementById("block-stage");
  const nodeEls = Array.from(document.querySelectorAll(".flow-node"));
  if (!stage || !nodeEls.length) return;

  const nodesMap = state.template.flow_layout.nodes || {};
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const el of nodeEls) {
    const pos = nodesMap[el.dataset.id];
    if (!pos) continue;
    const w = el.offsetWidth || 250;
    const h = el.offsetHeight || 96;
    minX = Math.min(minX, pos.x);
    minY = Math.min(minY, pos.y);
    maxX = Math.max(maxX, pos.x + w);
    maxY = Math.max(maxY, pos.y + h);
  }
  if (!Number.isFinite(minX)) return;

  const pad = 32;
  const contentW = Math.max(100, maxX - minX + pad * 2);
  const contentH = Math.max(100, maxY - minY + pad * 2);
  const scaleX = stage.clientWidth / contentW;
  const scaleY = stage.clientHeight / contentH;
  const zoom = Math.max(0.45, Math.min(1.15, Number(Math.min(scaleX, scaleY).toFixed(2))));

  state.template.flow_layout.viewport = {
    x: Math.round(-minX * zoom + pad * zoom),
    y: Math.round(-minY * zoom + pad * zoom),
    zoom,
  };
  applyViewportTransform();
}

function applyViewportTransform() {
  const vpEl = document.getElementById("block-viewport");
  if (!vpEl) return;
  const vp = state.template.flow_layout.viewport || { x: 0, y: 0, zoom: 1 };
  vpEl.style.transform = `translate(${vp.x || 0}px, ${vp.y || 0}px) scale(${vp.zoom || 1})`;
  const label = document.getElementById("block-zoom-label");
  if (label) label.textContent = `${Math.round((vp.zoom || 1) * 100)}%`;
  renderMinimap();
}

export function addResourceBlock(resourceKind) {
  const def = state.blockCatalog?.resources?.find((r) => r.id === resourceKind);
  if (!def) return;
  const id = `res-${resourceKind}-${zabbixUuid().slice(0, 6)}`;
  const count = (state.template.flow_layout.resources || []).length;
  state.template.flow_layout.resources.push({
    id,
    resource_kind: resourceKind,
    name: def.label,
    subtitle: def.subtitle,
    color: def.color,
  });
  state.template.flow_layout.nodes[id] = { x: 36, y: 40 + count * 140 };
  state.selectedId = id;
  callbacks.onChange?.();
  callbacks.toast?.(`Bloco de recurso "${def.label}" adicionado`);
}

export function addMetricFromResource(resourceNodeId, metricDef, customPos = null) {
  const resPos = state.template.flow_layout.nodes[resourceNodeId] || { x: 36, y: 40 };
  // Deduplicate key if already exists
  let key = metricDef.key_;
  const existingKeys = new Set(state.template.items.map((i) => i.key_));
  if (existingKeys.has(key)) {
    callbacks.toast?.(`A métrica "${metricDef.name}" (${key}) já existe no template`, true);
    return;
  }

  const id = zabbixUuid();
  const item = {
    id,
    uuid: id,
    name: metricDef.name,
    key_: key,
    type: metricDef.type || "Zabbix agent",
    value_type: metricDef.value_type || "float",
    interval: metricDef.interval || "1m",
    units: metricDef.units || "",
    history: "30d",
    trends: metricDef.value_type === "log" || metricDef.value_type === "text" || metricDef.value_type === "character" ? "0" : "365d",
    description: metricDef.description || "",
    snmp_oid: metricDef.snmp_oid || "",
    master_item_key: metricDef.master_item_key || "",
    http: metricDef.http ? structuredClone(metricDef.http) : {},
    preprocessing: metricDef.preprocessing ? structuredClone(metricDef.preprocessing) : [],
    tags: [],
    enabled: true,
  };
  state.template.items.push(item);
  state.template.flow_layout.nodes[id] = customPos || {
    x: resPos.x + 280,
    y: resPos.y + (state.template.items.length - 1) * 28,
  };
  state.template.flow_layout.edges.push({ from: resourceNodeId, to: id, kind: "resource" });
  state.selectedId = id;
  callbacks.onChange?.();
  callbacks.toast?.(`Métrica "${item.name}" conectada`);
}

export function addTriggerFromMetric(itemId, { pos = null, preset = "sustained" } = {}) {
  const item = state.template.items.find((i) => i.id === itemId);
  if (!item) return;
  const itemPos = state.template.flow_layout.nodes[itemId] || { x: 310, y: 40 };
  const portType = getMetricPortType(item);
  const id = zabbixUuid();

  let expression = `min(/TEMPLATE/${item.key_},30m)>90`;
  let recovery_mode = "recovery_expression";
  let recovery_expression = `max(/TEMPLATE/${item.key_},10m)<75`;
  let mode = "sustained_above";
  let priority = "high";
  let manual_close = false;

  if (preset === "nodata") {
    mode = "nodata";
    expression = `nodata(/TEMPLATE/${item.key_},15m)=1`;
    recovery_mode = "expression";
    recovery_expression = "";
  } else if (portType === "metric:log") {
    mode = "event_detected";
    expression = `nodata(/TEMPLATE/${item.key_},30m)=0`;
    recovery_mode = "expression";
    recovery_expression = "";
    manual_close = true;
  } else if (portType === "metric:text") {
    mode = "text_not_equals";
    expression = `last(/TEMPLATE/${item.key_})<>"ok"`;
    recovery_mode = "expression";
    recovery_expression = "";
  }

  const trigger = {
    id,
    uuid: id,
    name: `Alerta: ${item.name}`,
    expression,
    recovery_mode,
    recovery_expression,
    priority,
    opdata: portType === "metric:numeric" ? "Atual: {ITEM.LASTVALUE1}" : "",
    description: "",
    manual_close,
    enabled: true,
    builder_meta: {
      item_key: item.key_,
      item_name: item.name,
      mode,
      threshold: portType === "metric:text" ? "ok" : "90",
      duration: "30m",
      hysteresis_enabled: recovery_mode === "recovery_expression",
      recovery_threshold: recovery_mode === "recovery_expression" ? "75" : "",
      recovery_duration: "10m",
      exclude_window_enabled: false,
      exclude_start: "01:00",
      exclude_end: "05:00",
      manual_close,
    },
  };
  state.template.triggers.push(trigger);
  state.template.flow_layout.nodes[id] = pos || { x: itemPos.x + 340, y: itemPos.y };
  state.template.flow_layout.edges.push({ from: itemId, to: id, kind: "metric" });
  state.selectedId = id;
  callbacks.onChange?.();
  callbacks.toast?.(`Alerta conectado à métrica "${item.name}"`);
}

function isPortCompatible(outPortType, inPortType) {
  if (outPortType === "resource" && inPortType === "in:resource") return true;
  if (outPortType.startsWith("metric:") && inPortType === "in:metric") return true;
  if (outPortType === "macro" && (inPortType === "in:macro" || inPortType === "in:metric")) return true;
  if (outPortType.startsWith("metric:") && inPortType === "in:dependent") return true;
  return false;
}

function connectNodes(fromId, outPortType, toId, inPortType) {
  if (fromId === toId) return;
  if (!isPortCompatible(outPortType, inPortType)) {
    callbacks.toast?.("Conexão incompatível entre esses tipos de porta!", true);
    return;
  }

  const fromNode = findNode(fromId);
  const toNode = findNode(toId);
  if (!fromNode || !toNode) return;
  const fromKind = nodeKind(fromId);
  const toKind = nodeKind(toId);

  // Semantic action on connection!
  if (fromKind === "item" && toKind === "trigger") {
    const portType = getMetricPortType(fromNode);
    const meta = toNode.builder_meta || {
      mode: portType === "metric:log" ? "event_detected" : portType === "metric:text" ? "text_not_equals" : "sustained_above",
      threshold: portType === "metric:text" ? "ok" : "90",
      duration: "30m",
      hysteresis_enabled: portType === "metric:numeric",
      recovery_threshold: portType === "metric:numeric" ? "75" : "",
      recovery_duration: "10m",
    };
    meta.item_key = fromNode.key_;
    meta.item_name = fromNode.name;
    toNode.builder_meta = meta;
    // Update expression reference immediately
    if (portType === "metric:log") {
      toNode.expression = `nodata(/TEMPLATE/${fromNode.key_},${meta.duration || "30m"})=0`;
      toNode.recovery_mode = "expression";
      toNode.recovery_expression = "";
    } else if (portType === "metric:text") {
      toNode.expression = `last(/TEMPLATE/${fromNode.key_})<>"${meta.threshold || "ok"}"`;
      toNode.recovery_mode = "expression";
      toNode.recovery_expression = "";
    } else {
      toNode.expression = `min(/TEMPLATE/${fromNode.key_},${meta.duration || "30m"})>${meta.threshold || "90"}`;
      if (meta.hysteresis_enabled && meta.recovery_threshold) {
        toNode.recovery_mode = "recovery_expression";
        toNode.recovery_expression = `max(/TEMPLATE/${fromNode.key_},${meta.recovery_duration || "10m"})<${meta.recovery_threshold}`;
      }
    }
    callbacks.toast?.(`Métrica "${fromNode.name}" conectada à trigger "${toNode.name}"`);
  } else if (fromKind === "macro" && toKind === "trigger") {
    const macroName = fromNode.macro;
    const isDur = /DUR|TIME|WIN/i.test(macroName);
    const isRec = /REC/i.test(macroName);
    if (isDur) {
      toNode.expression = toNode.expression.replace(/,([^,)]+)\)/, `,${macroName})`);
      if (toNode.builder_meta) toNode.builder_meta.duration = macroName;
    } else if (isRec && toNode.recovery_expression) {
      toNode.recovery_expression = toNode.recovery_expression.replace(/([<>]=?)[^ )]+$/, `$1${macroName}`);
      if (toNode.builder_meta) toNode.builder_meta.recovery_threshold = macroName;
    } else {
      toNode.expression = toNode.expression.replace(/([<>]=?)(\d+(?:\.\d+)?|\{\$[A-Z0-9_.]+\})/, `$1${macroName}`);
      if (toNode.builder_meta) toNode.builder_meta.threshold = macroName;
    }
    callbacks.toast?.(`Macro ${macroName} aplicada na trigger "${toNode.name}"`);
  } else if (fromKind === "item" && toKind === "item") {
    toNode.type = "Dependent item";
    toNode.interval = "0";
    toNode.master_item_key = fromNode.key_;
    callbacks.toast?.(`"${toNode.name}" agora depende do item master "${fromNode.name}"`);
  }

  const edges = state.template.flow_layout.edges;
  if (!edges.some((e) => e.from === fromId && e.to === toId)) {
    edges.push({ from: fromId, to: toId, kind: fromKind });
  }
  callbacks.onChange?.();
}

function getPortCoords(nodeId, selector) {
  const vpEl = document.getElementById("block-viewport");
  const portEl = document.querySelector(`.flow-node[data-id="${nodeId}"] ${selector}`);
  if (!vpEl || !portEl) return null;
  const vp = state.template.flow_layout.viewport || { x: 0, y: 0, zoom: 1 };
  const zoom = vp.zoom || 1;
  const stageRect = document.getElementById("block-stage").getBoundingClientRect();
  const portRect = portEl.getBoundingClientRect();
  return {
    x: (portRect.left + portRect.width / 2 - stageRect.left - (vp.x || 0)) / zoom,
    y: (portRect.top + portRect.height / 2 - stageRect.top - (vp.y || 0)) / zoom,
  };
}

function bezierPath(x1, y1, x2, y2) {
  const dx = Math.max(60, Math.abs(x2 - x1) * 0.5);
  return `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
}

function drawTempWire(x1, y1, x2, y2) {
  const svg = document.getElementById("block-svg");
  if (!svg) return;
  let path = svg.querySelector("#temp-wire");
  if (!path) {
    path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("id", "temp-wire");
    path.setAttribute("class", "flow-wire temp");
    svg.appendChild(path);
  }
  path.setAttribute("d", bezierPath(x1, y1, x2, y2));
}

function removeTempWire() {
  document.getElementById("temp-wire")?.remove();
}

export function renderEdgesSvg() {
  const svg = document.getElementById("block-svg");
  if (!svg) return;
  svg.innerHTML = "";

  const edges = state.template.flow_layout.edges || [];
  edges.forEach((edge, idx) => {
    const p1 = getPortCoords(edge.from, ".port.out");
    const inSelector = edge.kind === "macro" ? ".port.in-macro, .port.in" : ".port.in";
    const p2 = getPortCoords(edge.to, inSelector);
    if (!p1 || !p2) return;

    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", bezierPath(p1.x, p1.y, p2.x, p2.y));
    path.setAttribute("class", `flow-wire kind-${edge.kind || "metric"}`);
    path.innerHTML = `<title>Clique para desconectar</title>`;
    path.addEventListener("click", (e) => {
      e.stopPropagation();
      state.template.flow_layout.edges.splice(idx, 1);
      renderEdgesSvg();
      callbacks.toast?.("Conexão removida");
    });
    svg.appendChild(path);
  });
}

function renderResourcePalette() {
  const bar = document.getElementById("block-resource-bar");
  if (!bar || !state.blockCatalog) return;
  bar.innerHTML = `
    <span class="muted bar-label">Adicionar recurso:</span>
    ${state.blockCatalog.resources
      .map(
        (r) =>
          `<button type="button" class="pill-btn resource-pill" data-add-res="${r.id}" style="--pill-color:${r.color}">+ ${escapeHtml(r.label)}</button>`
      )
      .join("")}
  `;
  bar.querySelectorAll("[data-add-res]").forEach((btn) => {
    btn.addEventListener("click", () => addResourceBlock(btn.dataset.addRes));
  });
}

export function renderBlockEditor() {
  const nodesLayer = document.getElementById("block-nodes");
  if (!nodesLayer) return;

  renderResourcePalette();
  autoLayoutFlow({ force: false });
  applyViewportTransform();

  const tpl = state.template;
  const fl = tpl.flow_layout;
  const allEmpty =
    (fl.resources || []).length === 0 &&
    tpl.items.length === 0 &&
    tpl.triggers.length === 0 &&
    tpl.discovery_rules.length === 0 &&
    tpl.macros.length === 0;

  document.getElementById("block-empty")?.classList.toggle("hidden", !allEmpty);
  nodesLayer.innerHTML = "";

  // 1. Resource Nodes
  for (const res of fl.resources || []) {
    const pos = fl.nodes[res.id] || { x: 36, y: 40 };
    const def = state.blockCatalog?.resources?.find((r) => r.id === res.resource_kind);
    const el = createNodeEl({
      id: res.id,
      kindClass: "resource",
      badge: "recurso",
      title: res.name,
      sub: res.subtitle || "Fonte de coleta",
      accent: res.color || "#2563eb",
      pos,
      portsIn: [],
      portsOut: [{ type: "resource", label: "Métricas" }],
      footerHtml: def
        ? `<div class="node-quick-row">
            <select class="node-quick-select" data-quick-metric="${res.id}">
              <option value="">+ Conectar métrica compatível…</option>
              ${def.metrics.map((m) => `<option value="${escapeHtml(m.id)}">${escapeHtml(m.name)}</option>`).join("")}
            </select>
          </div>`
        : "",
    });
    const sel = el.querySelector("[data-quick-metric]");
    sel?.addEventListener("change", (e) => {
      e.stopPropagation();
      const metricDef = def?.metrics?.find((m) => m.id === sel.value);
      if (metricDef) addMetricFromResource(res.id, metricDef);
      sel.value = "";
    });
    sel?.addEventListener("pointerdown", (e) => e.stopPropagation());
    nodesLayer.appendChild(el);
  }

  // 2. Metric (Item) Nodes
  for (const item of tpl.items) {
    const pos = fl.nodes[item.id] || { x: 310, y: 40 };
    const portType = getMetricPortType(item);
    const preprocCount = (item.preprocessing || []).length;
    const subParts = [item.type, item.interval];
    if (item.units) subParts.push(item.units);
    if (preprocCount) subParts.push(`${preprocCount} transf.`);
    const el = createNodeEl({
      id: item.id,
      kindClass: "item",
      badge: portType === "metric:log" ? "log" : portType === "metric:text" ? "texto" : "métrica",
      title: item.name,
      sub: subParts.join(" · "),
      pos,
      portsIn: [
        { type: "in:resource", cls: "in", label: "Fonte" },
        { type: "in:macro", cls: "in in-macro", label: "Macro" },
      ],
      portsOut: [{ type: portType, label: "Valor" }],
      footerHtml: `<div class="node-quick-row">
        <code class="node-key">${escapeHtml(item.key_)}</code>
        <button type="button" class="mini-action" data-add-trig="${item.id}" title="Criar alerta conectado a esta métrica">+ Alerta</button>
      </div>`,
    });
    const btn = el.querySelector("[data-add-trig]");
    btn?.addEventListener("click", (e) => {
      e.stopPropagation();
      addTriggerFromMetric(item.id);
    });
    btn?.addEventListener("pointerdown", (e) => e.stopPropagation());
    nodesLayer.appendChild(el);
  }

  // 3. Condition / Alert (Trigger) Nodes
  for (const trig of tpl.triggers) {
    const pos = fl.nodes[trig.id] || { x: 650, y: 40 };
    const boundItems = getBoundItemsForTrigger(trig);
    const isUnbound = boundItems.length === 0;
    const badges = [trig.priority];
    if (trig.recovery_mode === "recovery_expression") badges.push("histerese");
    if (trig.manual_close) badges.push("manual");
    const bindingHtml = isUnbound
      ? `<div class="binding-pill unbound" title="Esta trigger não aponta para nenhuma métrica do template. Arraste um fio de uma Métrica até a porta esquerda.">⚠ Sem métrica vinculada</div>`
      : `<div class="binding-pill bound" title="Amarrada à(s) métrica(s): ${escapeHtml(boundItems.map((i) => i.key_).join(", "))}">🔗 ${escapeHtml(boundItems.map((i) => i.name).join(" + "))}</div>`;

    const el = createNodeEl({
      id: trig.id,
      kindClass: `trigger prio-${trig.priority.replace(/\s+/g, "-")}${isUnbound ? " unbound-node" : ""}`,
      badge: trig.priority,
      title: trig.name,
      sub: trig.expression,
      pos,
      portsIn: [
        { type: "in:metric", cls: "in", label: "Métrica" },
        { type: "in:macro", cls: "in in-macro", label: "Macro" },
      ],
      portsOut: [],
      footerHtml: `${bindingHtml}<div class="node-badges">${badges.map((b) => `<span class="tiny-tag">${escapeHtml(b)}</span>`).join("")}</div>`,
    });
    nodesLayer.appendChild(el);
  }

  // 4. LLD Discovery Rule Nodes
  for (const rule of tpl.discovery_rules || []) {
    const pos = fl.nodes[rule.id] || { x: 650, y: 260 };
    const filtersCount = (rule.filter?.conditions || []).length;
    const itemProtos = (rule.item_prototypes || []).length;
    const trigProtos = (rule.trigger_prototypes || []).length;
    const el = createNodeEl({
      id: rule.id,
      kindClass: "lld",
      badge: "LLD",
      title: rule.name,
      sub: `${rule.key_} · ${rule.interval}`,
      accent: "#7c3aed",
      pos,
      portsIn: [
        { type: "in:resource", cls: "in", label: "Recurso" },
        { type: "in:macro", cls: "in in-macro", label: "Macro" },
      ],
      portsOut: [],
      footerHtml: `<div class="node-badges">
        <span class="tiny-tag">${filtersCount} filtros</span>
        <span class="tiny-tag">${itemProtos} itens</span>
        <span class="tiny-tag">${trigProtos} triggers</span>
      </div>`,
    });
    nodesLayer.appendChild(el);
  }

  // 5. Macro Nodes
  for (const macro of tpl.macros) {
    const pos = fl.nodes[macro.id] || { x: 310, y: 340 };
    const el = createNodeEl({
      id: macro.id,
      kindClass: "macro",
      badge: "macro",
      title: macro.macro,
      sub: `= ${macro.type === "secret" ? "••••••" : macro.value || "(vazio)"}`,
      pos,
      portsIn: [],
      portsOut: [{ type: "macro", label: "Param" }],
      footerHtml: macro.description ? `<div class="node-desc">${escapeHtml(macro.description)}</div>` : "",
    });
    nodesLayer.appendChild(el);
  }

  requestAnimationFrame(() => {
    renderEdgesSvg();
    renderMinimap();
    if (document.getElementById("block-search")?.value?.trim()) {
      applyBlockSearch(false);
    }
  });
}

function createNodeEl({ id, kindClass, badge, title, sub, accent = "", pos, portsIn, portsOut, footerHtml }) {
  const el = document.createElement("div");
  el.className = `flow-node ${kindClass}${state.selectedId === id ? " selected" : ""}`;
  el.dataset.id = id;
  el.style.left = `${pos.x}px`;
  el.style.top = `${pos.y}px`;
  if (accent) el.style.setProperty("--node-accent", accent);

  el.innerHTML = `
    <div class="flow-node-head">
      <span class="chip ${kindClass.split(" ")[0]}">${escapeHtml(badge)}</span>
      <span class="flow-node-title">${escapeHtml(title)}</span>
      <button type="button" class="node-del" title="Remover bloco">×</button>
    </div>
    <div class="flow-node-sub">${escapeHtml(sub)}</div>
    ${footerHtml || ""}
    <div class="ports-col left">
      ${portsIn
        .map(
          (p) =>
            `<span class="port ${p.cls}" data-port-dir="in" data-port-type="${p.type}" title="Entrada: ${p.label}"></span>`
        )
        .join("")}
    </div>
    <div class="ports-col right">
      ${portsOut
        .map(
          (p) =>
            `<span class="port out" data-port-dir="out" data-port-type="${p.type}" title="Arraste para conectar (${p.label})"></span>`
        )
        .join("")}
    </div>
  `;

  // Drag node
  el.addEventListener("pointerdown", (e) => {
    if (e.target.closest(".port") || e.target.closest("button") || e.target.closest("select")) return;
    e.stopPropagation();
    const vp = state.template.flow_layout.viewport || { x: 0, y: 0, zoom: 1 };
    const zoom = vp.zoom || 1;
    const stageRect = document.getElementById("block-stage").getBoundingClientRect();
    const curPos = state.template.flow_layout.nodes[id] || pos;
    draggingNode = {
      nodeId: id,
      offsetX: (e.clientX - stageRect.left - (vp.x || 0)) / zoom - curPos.x,
      offsetY: (e.clientY - stageRect.top - (vp.y || 0)) / zoom - curPos.y,
    };
    state.selectedId = id;
    document.querySelectorAll(".flow-node.selected").forEach((n) => n.classList.remove("selected"));
    el.classList.add("selected");
    callbacks.onSelect?.(id);
  });

  // Delete node
  el.querySelector(".node-del").addEventListener("click", (e) => {
    e.stopPropagation();
    callbacks.onRemove?.(id);
  });

  // Start wire connection from output port
  el.querySelectorAll(".port.out").forEach((port) => {
    port.addEventListener("pointerdown", (e) => {
      e.stopPropagation();
      const coords = getPortCoords(id, ".port.out");
      if (!coords) return;
      const outType = port.dataset.portType;
      connectingFrom = { nodeId: id, portType: outType, startX: coords.x, startY: coords.y };
      // Highlight compatible target ports
      document.querySelectorAll('.port[data-port-dir="in"]').forEach((inPort) => {
        const targetId = inPort.closest(".flow-node")?.dataset.id;
        if (targetId && targetId !== id && isPortCompatible(outType, inPort.dataset.portType)) {
          inPort.classList.add("compatible");
        }
      });
    });
  });

  // Drop wire connection on input port
  el.querySelectorAll('.port[data-port-dir="in"]').forEach((inPort) => {
    inPort.addEventListener("pointerup", (e) => {
      if (!connectingFrom) return;
      e.stopPropagation();
      connectNodes(connectingFrom.nodeId, connectingFrom.portType, id, inPort.dataset.portType);
      connectingFrom = null;
      removeTempWire();
      document.querySelectorAll(".port.compatible").forEach((p) => p.classList.remove("compatible"));
    });
  });

  return el;
}
