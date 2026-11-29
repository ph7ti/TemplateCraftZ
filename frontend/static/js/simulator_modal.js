/**
 * Anti-Fatigue Visual Trigger Simulator Modal.
 * Lets non-specialists stress-test any trigger visually against short spikes,
 * sustained overload, flapping oscillations, backup windows and reboots before
 * publishing to Zabbix.
 */

import { api, escapeHtml } from "./api.js";
import { state } from "./state.js";

let _toast = () => {};
let _scenarios = [];
let _selectedScenario = "short_spike";
let _lastResult = null;

function renderChartSvg(data) {
  const pts = data.points || [];
  if (!pts.length) return `<p class="muted">Sem pontos para exibir.</p>`;

  const W = 760;
  const H = 250;
  const padL = 48;
  const padR = 18;
  const padT = 22;
  const padB = 34;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;

  const vals = pts.map((p) => Number(p.value));
  if (Number.isFinite(data.threshold)) vals.push(Number(data.threshold));
  if (Number.isFinite(data.recovery_threshold)) vals.push(Number(data.recovery_threshold));

  let minV = Math.min(...vals);
  let maxV = Math.max(...vals);
  if (maxV <= minV) {
    maxV = minV + 10;
  }
  const margin = (maxV - minV) * 0.12;
  minV = Math.max(0, minV - margin);
  maxV = maxV + margin;

  const xOf = (idx) => padL + (pts.length <= 1 ? 0 : (idx / (pts.length - 1)) * innerW);
  const yOf = (val) => padT + innerH - ((val - minV) / (maxV - minV)) * innerH;

  // Background bands: excluded window (blue-gray) & problem state (red)
  let bandsSvg = "";
  const stepW = pts.length > 1 ? innerW / (pts.length - 1) : innerW;
  for (let i = 0; i < pts.length; i++) {
    const p = pts[i];
    const x = xOf(i);
    if (p.in_excluded_window) {
      bandsSvg += `<rect x="${x.toFixed(1)}" y="${padT}" width="${(stepW + 0.6).toFixed(1)}" height="${innerH}" class="sim-band-window" />`;
    }
    if (p.state === "problem") {
      bandsSvg += `<rect x="${x.toFixed(1)}" y="${padT}" width="${(stepW + 0.6).toFixed(1)}" height="${innerH}" class="sim-band-problem" />`;
    } else if (p.state === "suppressed") {
      bandsSvg += `<rect x="${x.toFixed(1)}" y="${padT}" width="${(stepW + 0.6).toFixed(1)}" height="${innerH}" class="sim-band-suppressed" />`;
    }
  }

  // Horizontal grid lines (4 ticks)
  let gridSvg = "";
  for (let t = 0; t <= 4; t++) {
    const frac = t / 4;
    const val = minV + (maxV - minV) * (1 - frac);
    const y = padT + innerH * frac;
    const label = val >= 1000 ? `${Math.round(val / 60)}m` : Number.isInteger(val) ? String(val) : val.toFixed(0);
    gridSvg += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" class="sim-grid-line" />`;
    gridSvg += `<text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" class="sim-axis-label">${escapeHtml(label)}</text>`;
  }

  // X-axis time ticks (6 ticks)
  let xTicksSvg = "";
  const tickCount = Math.min(6, pts.length);
  for (let i = 0; i < tickCount; i++) {
    const idx = Math.round((i / Math.max(1, tickCount - 1)) * (pts.length - 1));
    const x = xOf(idx);
    xTicksSvg += `<text x="${x.toFixed(1)}" y="${H - 10}" text-anchor="middle" class="sim-axis-label">${escapeHtml(pts[idx].time)}</text>`;
  }

  // Threshold and Hysteresis lines
  let linesSvg = "";
  if (Number.isFinite(data.threshold)) {
    const yThr = yOf(Number(data.threshold));
    linesSvg += `<line x1="${padL}" y1="${yThr.toFixed(1)}" x2="${W - padR}" y2="${yThr.toFixed(1)}" class="sim-line-threshold" />`;
    linesSvg += `<text x="${W - padR - 4}" y="${Math.max(padT + 12, yThr - 5).toFixed(1)}" text-anchor="end" class="sim-tag-threshold">Disparo: ${escapeHtml(String(data.threshold))}</text>`;
  }
  if (data.recovery_threshold !== null && data.recovery_threshold !== undefined && Number.isFinite(Number(data.recovery_threshold))) {
    const yRec = yOf(Number(data.recovery_threshold));
    linesSvg += `<line x1="${padL}" y1="${yRec.toFixed(1)}" x2="${W - padR}" y2="${yRec.toFixed(1)}" class="sim-line-recovery" />`;
    linesSvg += `<text x="${W - padR - 4}" y="${Math.min(padT + innerH - 4, yRec + 13).toFixed(1)}" text-anchor="end" class="sim-tag-recovery">Histerese: ${escapeHtml(String(data.recovery_threshold))}</text>`;
  }

  // Metric polyline
  const polyPoints = pts.map((p, i) => `${xOf(i).toFixed(1)},${yOf(Number(p.value)).toFixed(1)}`).join(" ");
  const curveSvg = `<polyline fill="none" points="${polyPoints}" class="sim-metric-line" />`;

  // Event markers (problem open / recovery)
  let markersSvg = "";
  for (const ev of data.events || []) {
    const x = xOf(ev.minute);
    const y = yOf(Number(ev.value));
    const cls = ev.type === "problem" ? "sim-dot-problem" : "sim-dot-recovery";
    markersSvg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="5" class="${cls}"><title>${escapeHtml(ev.time)} — ${escapeHtml(ev.label)}</title></circle>`;
  }

  return `
    <svg viewBox="0 0 ${W} ${H}" class="sim-chart-svg" role="img" aria-label="Gráfico de simulação anti-fadiga">
      ${bandsSvg}
      ${gridSvg}
      ${linesSvg}
      ${curveSvg}
      ${markersSvg}
      ${xTicksSvg}
    </svg>
    <div class="sim-legend">
      <span><i class="sim-swatch metric"></i> Métrica simulada</span>
      <span><i class="sim-swatch threshold"></i> Limiar de disparo</span>
      <span><i class="sim-swatch recovery"></i> Recuperação (histerese)</span>
      <span><i class="sim-swatch problem"></i> Alerta aberto (PROBLEM)</span>
      <span><i class="sim-swatch window"></i> Janela de backup / suprimido</span>
    </div>
  `;
}

function renderMacroOverrideInputs(trigger) {
  const wrap = document.getElementById("sim-macro-overrides");
  if (!wrap) return;
  const exprText = `${trigger?.expression || ""} ${trigger?.recovery_expression || ""}`;
  const matches = [...new Set(exprText.match(/\{\$[A-Z0-9_.\-]+\}/g) || [])];
  if (!matches.length) {
    wrap.innerHTML = `<span class="muted small">Esta trigger não utiliza macros <code>{$...}</code>.</span>`;
    return;
  }
  const existingMap = {};
  (state.template.macros || []).forEach((m) => {
    existingMap[m.macro] = m.value;
  });
  wrap.innerHTML = matches
    .map(
      (macro) => `
      <label class="sim-macro-chip">
        <span>${escapeHtml(macro)}</span>
        <input type="text" data-sim-macro="${escapeHtml(macro)}" value="${escapeHtml(existingMap[macro] ?? "")}" placeholder="valor" />
      </label>`
    )
    .join("");
  wrap.querySelectorAll("input[data-sim-macro]").forEach((inp) => {
    inp.addEventListener("change", () => runSimulation());
  });
}

function renderResult(res) {
  _lastResult = res;
  const out = document.getElementById("sim-output");
  if (!out) return;

  const v = res.verdict || {};
  const m = res.metrics || {};
  const statusClass = v.status === "protected" ? "ok" : v.status === "warning" ? "warn" : "ok";

  const eventsHtml =
    (res.events || []).length > 0
      ? `<ul class="sim-events-list">${res.events
          .map(
            (ev) =>
              `<li class="sim-ev-${ev.type}"><strong>${escapeHtml(ev.time)}</strong> — ${escapeHtml(ev.label)}</li>`
          )
          .join("")}</ul>`
      : `<p class="muted small">Nenhum alerta disparado durante toda a simulação.</p>`;

  out.innerHTML = `
    <div class="sim-verdict ${statusClass}">
      <div>
        <strong>${escapeHtml(v.title || "Simulação concluída")}</strong>
        <p>${escapeHtml(v.detail || "")}</p>
      </div>
      <span class="badge ${statusClass}">${m.noise_reduction_pct >= 0 && m.naive_alerts_fired > 0 ? `-${m.noise_reduction_pct}% ruído` : `${m.alerts_fired} alerta(s)`}</span>
    </div>

    <div class="sim-kpi-grid">
      <div class="sim-kpi">
        <span class="muted small">Sua Trigger</span>
        <strong>${m.alerts_fired} alerta(s)</strong>
      </div>
      <div class="sim-kpi">
        <span class="muted small">Trigger Ingênua (last)</span>
        <strong>${m.naive_alerts_fired} alerta(s)</strong>
      </div>
      <div class="sim-kpi">
        <span class="muted small">Tempo em Problema</span>
        <strong>${m.problem_minutes} min</strong>
      </div>
      <div class="sim-kpi">
        <span class="muted small">Suprimido (Backup)</span>
        <strong>${m.suppressed_minutes} min</strong>
      </div>
    </div>

    <div class="sim-chart-card">
      ${renderChartSvg(res)}
    </div>

    <div class="sim-details-grid">
      <div class="subcard">
        <strong>Expressão Avaliada (com macros resolvidas)</strong>
        <code class="sim-code">${escapeHtml(res.resolved_expression || "")}</code>
        ${
          res.resolved_recovery_expression
            ? `<div class="muted small" style="margin-top:6px;">Histerese (recuperação):</div><code class="sim-code">${escapeHtml(res.resolved_recovery_expression)}</code>`
            : `<div class="muted small" style="margin-top:6px;">Sem expressão de histerese configurada.</div>`
        }
      </div>
      <div class="subcard">
        <strong>Linha do Tempo de Eventos (${(res.events || []).length})</strong>
        ${eventsHtml}
      </div>
    </div>
  `;
}

async function runSimulation() {
  const out = document.getElementById("sim-output");
  const select = document.getElementById("sim-trigger-select");
  const triggerId = select?.value;
  const trigger = (state.template.triggers || []).find((t) => t.id === triggerId);
  if (!trigger) {
    if (out) out.innerHTML = `<p class="muted">Adicione pelo menos uma trigger ao template para simular cenários de fadiga.</p>`;
    return;
  }

  const macroOverrides = {};
  document.querySelectorAll("#sim-macro-overrides input[data-sim-macro]").forEach((inp) => {
    if (inp.value.trim()) macroOverrides[inp.dataset.simMacro] = inp.value.trim();
  });

  const customParams =
    _selectedScenario === "custom"
      ? {
          baseline: Number(document.getElementById("sim-custom-base")?.value || 35),
          peak_value: Number(document.getElementById("sim-custom-peak")?.value || 96),
          spike_minutes: Number(document.getElementById("sim-custom-dur")?.value || 20),
          start_hour: Number(document.getElementById("sim-custom-hour")?.value || 10),
        }
      : undefined;

  try {
    const res = await api("/triggers/simulate", {
      method: "POST",
      body: JSON.stringify({
        trigger,
        macros: state.template.macros || [],
        scenario_id: _selectedScenario,
        custom_params: customParams,
        macro_overrides: macroOverrides,
      }),
    });
    renderResult(res);
  } catch (err) {
    if (out) out.innerHTML = `<div class="sim-verdict warn"><strong>Não foi possível simular esta trigger</strong><p>${escapeHtml(err.message)}</p></div>`;
  }
}

async function ensureScenariosLoaded() {
  if (_scenarios.length) return;
  try {
    const res = await api("/triggers/scenarios");
    _scenarios = res.scenarios || [];
  } catch {
    _scenarios = [
      { id: "short_spike", title: "Pico curto (4 min)", subtitle: "Deve ser ignorado." },
      { id: "sustained_overload", title: "Sobrecarga sustentada", subtitle: "Deve disparar e recuperar." },
      { id: "flapping_oscillation", title: "Oscilação / Flapping", subtitle: "Testa histerese." },
      { id: "backup_window_load", title: "Janela de backup (01:00–05:00)", subtitle: "Testa supressão de janela." },
      { id: "custom", title: "Personalizado", subtitle: "Defina basal, pico e duração." },
    ];
  }
  const tabs = document.getElementById("sim-scenarios-list");
  if (!tabs) return;
  tabs.innerHTML = _scenarios
    .map(
      (sc) => `
      <button type="button" class="sim-scenario-btn ${sc.id === _selectedScenario ? "active" : ""}" data-scenario="${escapeHtml(sc.id)}" title="${escapeHtml(sc.subtitle || "")}">
        ${escapeHtml(sc.title)}
      </button>`
    )
    .join("");
  tabs.querySelectorAll("[data-scenario]").forEach((btn) => {
    btn.addEventListener("click", () => {
      _selectedScenario = btn.dataset.scenario;
      tabs.querySelectorAll("[data-scenario]").forEach((b) => b.classList.toggle("active", b === btn));
      document.getElementById("sim-custom-box")?.classList.toggle("hidden", _selectedScenario !== "custom");
      runSimulation();
    });
  });
}

export async function openSimulatorModal(triggerId = null) {
  const modal = document.getElementById("simulator-modal");
  if (!modal) return;
  await ensureScenariosLoaded();

  const triggers = state.template.triggers || [];
  const select = document.getElementById("sim-trigger-select");
  if (select) {
    if (!triggers.length) {
      select.innerHTML = `<option value="">Nenhuma trigger neste template</option>`;
    } else {
      select.innerHTML = triggers
        .map((t) => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.name || t.expression)}</option>`)
        .join("");
      const targetId =
        triggerId && triggers.some((t) => t.id === triggerId)
          ? triggerId
          : state.selectedId && triggers.some((t) => t.id === state.selectedId)
          ? state.selectedId
          : triggers[0].id;
      select.value = targetId;
    }
  }

  const activeTrig = triggers.find((t) => t.id === select?.value);
  renderMacroOverrideInputs(activeTrig);
  document.getElementById("sim-custom-box")?.classList.toggle("hidden", _selectedScenario !== "custom");
  modal.classList.remove("hidden");
  await runSimulation();
}

export function initSimulatorModal({ toast } = {}) {
  if (toast) _toast = toast;
  const modal = document.getElementById("simulator-modal");
  if (!modal) return;

  document.getElementById("simulator-btn")?.addEventListener("click", () => openSimulatorModal());
  document.getElementById("close-simulator-modal")?.addEventListener("click", () => modal.classList.add("hidden"));
  document.getElementById("sim-trigger-select")?.addEventListener("change", (e) => {
    const trig = (state.template.triggers || []).find((t) => t.id === e.target.value);
    renderMacroOverrideInputs(trig);
    runSimulation();
  });
  document.getElementById("sim-run-btn")?.addEventListener("click", () => {
    runSimulation();
    _toast("Simulação atualizada");
  });
  ["sim-custom-base", "sim-custom-peak", "sim-custom-dur", "sim-custom-hour"].forEach((id) => {
    document.getElementById(id)?.addEventListener("change", () => runSimulation());
  });
}
