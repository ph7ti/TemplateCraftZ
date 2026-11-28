(() => {
  "use strict";

  const state = {
    template: blankTemplate(),
    selectedId: null,
    saved: [],
  };

  const els = {
    canvas: document.getElementById("canvas"),
    canvasEmpty: document.getElementById("canvas-empty"),
    inspector: document.getElementById("inspector-form"),
    inspectorEmpty: document.getElementById("inspector-empty"),
    savedList: document.getElementById("saved-list"),
    examplesList: document.getElementById("examples-list"),
    baseTemplatesList: document.getElementById("base-templates-list"),
    toast: document.getElementById("toast"),
    exportMenu: document.getElementById("export-menu"),
  };

  function blankTemplate() {
    return {
      id: crypto.randomUUID ? crypto.randomUUID() : String(Date.now()),
      name: "",
      description: "",
      version: "6.0",
      groups: [],
      items: [],
      triggers: [],
      macros: [],
      updated_at: "",
    };
  }

  function uid(prefix) {
    return `${prefix}-${Math.random().toString(36).slice(2, 10)}`;
  }

  function toast(message, isError = false) {
    els.toast.textContent = message;
    els.toast.classList.remove("hidden");
    els.toast.classList.toggle("error", isError);
    clearTimeout(toast._t);
    toast._t = setTimeout(() => els.toast.classList.add("hidden"), 2800);
  }

  async function api(path, options = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `Erro ${res.status}`);
    return data;
  }

  function setTemplate(template) {
    state.template = normalizeTemplate(template);
    state.selectedId = null;
    syncInputs();
    render();
    renderSaved();
  }

  function normalizeTemplate(t) {
    return {
      ...blankTemplate(),
      ...t,
      groups: Array.isArray(t.groups) ? t.groups : [],
      items: Array.isArray(t.items) ? t.items : [],
      triggers: Array.isArray(t.triggers) ? t.triggers : [],
      macros: Array.isArray(t.macros) ? t.macros : [],
    };
  }

  function syncInputs() {
    document.getElementById("tpl-name").value = state.template.name || "";
    document.getElementById("tpl-description").value = state.template.description || "";
    document.getElementById("tpl-version").value = state.template.version || "6.0";
    document.getElementById("tpl-groups").value = (state.template.groups || []).join(", ");
  }

  function readInputs() {
    state.template.name = document.getElementById("tpl-name").value.trim();
    state.template.description = document.getElementById("tpl-description").value.trim();
    state.template.version = document.getElementById("tpl-version").value;
    state.template.groups = document.getElementById("tpl-groups").value
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  }

  function addBlock(type) {
    readInputs();
    let node;
    if (type === "item") {
      node = {
        id: uid("item"),
        name: "Novo item",
        key_: "item.key",
        type: "Zabbix agent",
        value_type: "unsigned",
        data_type: "decimal",
        interval: "1m",
        units: "",
        description: "",
        history: "90d",
        trends: "365d",
        enabled: true,
      };
      state.template.items.push(node);
    } else if (type === "trigger") {
      node = {
        id: uid("trig"),
        name: "Nova trigger",
        expression: "last(/TEMPLATE/item.key)>0",
        priority: "warning",
        description: "",
        enabled: true,
      };
      state.template.triggers.push(node);
    } else {
      node = {
        id: uid("macro"),
        macro: "{$MACRO}",
        value: "",
        description: "",
      };
      state.template.macros.push(node);
    }
    state.selectedId = node.id;
    render();
    renderInspector();
  }

  function removeNode(id) {
    readInputs();
    state.template.items = state.template.items.filter((i) => i.id !== id);
    state.template.triggers = state.template.triggers.filter((t) => t.id !== id);
    state.template.macros = state.template.macros.filter((m) => m.id !== id);
    if (state.selectedId === id) state.selectedId = null;
    render();
    renderInspector();
  }

  function findNode(id) {
    return (
      state.template.items.find((i) => i.id === id) ||
      state.template.triggers.find((t) => t.id === id) ||
      state.template.macros.find((m) => m.id === id) ||
      null
    );
  }

  function nodeKind(id) {
    if (state.template.items.some((i) => i.id === id)) return "item";
    if (state.template.triggers.some((t) => t.id === id)) return "trigger";
    if (state.template.macros.some((m) => m.id === id)) return "macro";
    return null;
  }

  function render() {
    const hasNodes =
      state.template.items.length + state.template.triggers.length + state.template.macros.length > 0;
    els.canvasEmpty.classList.toggle("hidden", hasNodes);

    els.canvas.querySelectorAll(".node").forEach((n) => n.remove());
    const nodes = [
      ...state.template.items.map((n) => ({ kind: "item", data: n })),
      ...state.template.triggers.map((n) => ({ kind: "trigger", data: n })),
      ...state.template.macros.map((n) => ({ kind: "macro", data: n })),
    ];

    for (const { kind, data } of nodes) {
      const el = document.createElement("div");
      el.className = `node ${kind}${state.selectedId === data.id ? " selected" : ""}`;
      el.draggable = true;
      el.dataset.id = data.id;
      el.innerHTML = `
        <span class="chip ${kind}">${kind}</span>
        <div class="grow">
          <div class="title"></div>
          <div class="sub"></div>
        </div>
        <button class="remove" title="Remover">×</button>
      `;
      el.querySelector(".title").textContent = data.name || data.macro || "Sem nome";
      el.querySelector(".sub").textContent =
        kind === "item" ? `${data.key_} · ${data.interval}` :
        kind === "trigger" ? `${data.priority} · ${data.expression}` :
        data.value || "(sem valor)";
      el.querySelector(".remove").addEventListener("click", (e) => {
        e.stopPropagation();
        removeNode(data.id);
      });
      el.addEventListener("click", () => {
        state.selectedId = data.id;
        render();
      });
      el.addEventListener("dragstart", (e) => {
        e.dataTransfer.setData("text/plain", data.id);
      });
      els.canvas.appendChild(el);
    }
    renderInspector();
  }

  function field(labelText, name, value, opts = {}) {
    const { type = "text", options = null, placeholder = "" } = opts;
    const id = `f-${name}`;
    let control;
    if (type === "select") {
      control = `<select id="${id}" data-field="${name}">${options
        .map((o) => `<option value="${o}" ${o === value ? "selected" : ""}>${o}</option>`)
        .join("")}</select>`;
    } else if (type === "textarea") {
      control = `<textarea id="${id}" data-field="${name}" rows="2" placeholder="${placeholder}"></textarea>`;
    } else if (type === "checkbox") {
      control = `<input id="${id}" data-field="${name}" type="checkbox" ${value ? "checked" : ""} />`;
    } else {
      control = `<input id="${id}" data-field="${name}" type="${type}" value="${String(value ?? "").replace(/"/g, "&quot;")}" placeholder="${placeholder}" />`;
    }
    return `<div class="field"><label>${labelText}</label>${control}</div>`;
  }

  function renderInspector() {
    const node = state.selectedId ? findNode(state.selectedId) : null;
    if (!node) {
      els.inspector.classList.add("hidden");
      els.inspectorEmpty.classList.remove("hidden");
      return;
    }
    els.inspector.classList.remove("hidden");
    els.inspectorEmpty.classList.add("hidden");
    const kind = nodeKind(node.id);
    let html = `<h2>${kind}</h2>`;

    if (kind === "item") {
      html += field("Nome", "name", node.name);
      html += field("Key", "key_", node.key_);
      html += field("Tipo", "type", node.type, {
        type: "select",
        options: [
          "Zabbix agent",
          "Zabbix agent (active)",
          "Simple check",
          "SNMP agent",
          "Script",
          "HTTP agent",
          "Dependent item",
          "Calculated",
        ],
      });
      html += field("Value type", "value_type", node.value_type, {
        type: "select",
        options: ["unsigned", "float", "character", "log", "text"],
      });
      html += field("Data type", "data_type", node.data_type, {
        type: "select",
        options: ["decimal", "octal", "hexadecimal", "boolean"],
      });
      html += field("Intervalo", "interval", node.interval, { placeholder: "1m" });
      html += field("Unidade", "units", node.units, { placeholder: "B, %, s" });
      html += field("History", "history", node.history, { placeholder: "90d" });
      html += field("Trends", "trends", node.trends, { placeholder: "365d" });
      html += field("Descrição", "description", node.description, { type: "textarea" });
      html += field("Ativo", "enabled", node.enabled, { type: "checkbox" });
    } else if (kind === "trigger") {
      html += field("Nome", "name", node.name);
      html += field("Expressão", "expression", node.expression, { placeholder: "last(/HOST/key)>0" });
      html += field("Prioridade", "priority", node.priority, {
        type: "select",
        options: ["not classified", "information", "warning", "average", "high", "disaster"],
      });
      html += field("Descrição", "description", node.description, { type: "textarea" });
      html += field("Ativo", "enabled", node.enabled, { type: "checkbox" });
    } else {
      html += field("Macro", "macro", node.macro, { placeholder: "{$MACRO}" });
      html += field("Valor", "value", node.value);
      html += field("Descrição", "description", node.description, { type: "textarea" });
    }

    html += `<div class="form-actions"><button type="button" class="btn danger" id="delete-node">Excluir</button><button type="submit" class="btn primary">Aplicar</button></div>`;
    els.inspector.innerHTML = html;

    els.inspector.querySelectorAll("[data-field]").forEach((input) => {
      input.addEventListener("input", () => {
        const key = input.dataset.field;
        const value = input.type === "checkbox" ? input.checked : input.value;
        node[key] = value;
        renderNodeSummary(node.id);
      });
    });
    els.inspector.querySelector("#delete-node").addEventListener("click", () => removeNode(node.id));
    els.inspector.onsubmit = (e) => {
      e.preventDefault();
      toast("Propriedades aplicadas");
    };
  }

  function renderNodeSummary(id) {
    const node = findNode(id);
    if (!node) return;
    const el = els.canvas.querySelector(`.node[data-id="${id}"]`);
    if (!el) return;
    const kind = nodeKind(id);
    el.querySelector(".title").textContent = node.name || node.macro || "Sem nome";
    el.querySelector(".sub").textContent =
      kind === "item" ? `${node.key_} · ${node.interval}` :
      kind === "trigger" ? `${node.priority} · ${node.expression}` :
      node.value || "(sem valor)";
  }

  async function loadExamples() {
    try {
      const data = await api("/api/examples");
      renderExamples(data.examples || []);
    } catch (err) {
      toast(err.message, true);
    }
  }

  async function loadBaseTemplates() {
    try {
      const data = await api("/api/base-templates");
      renderBaseTemplates(data.templates || []);
    } catch (err) {
      toast(err.message, true);
    }
  }

  function renderBaseTemplates(templates) {
    if (!els.baseTemplatesList) return;
    els.baseTemplatesList.innerHTML = "";
    if (!templates.length) {
      els.baseTemplatesList.innerHTML = `<p class="empty-hint">Nenhum template base disponível.</p>`;
      return;
    }
    for (const template of templates) {
      const item = document.createElement("div");
      item.className = "saved-item";
      item.textContent = template.title;
      item.addEventListener("click", () => {
        const next = blankTemplate();
        next.name = template.title;
        next.description = template.description || "";
        next.groups = ["Templates/Operating systems"];
        next.items = (template.items || []).map((i) => ({ ...i, id: uid("item") }));
        next.triggers = (template.triggers || []).map((t) => ({ ...t, id: uid("trig") }));
        next.macros = (template.macros || []).map((m) => ({ ...m, id: uid("macro") }));
        setTemplate(next);
        toast(`${template.title} carregado com ${next.items.length} itens`);
      });
      els.baseTemplatesList.appendChild(item);
    }
  }

  function renderExamples(examples) {
    if (!els.examplesList) return;
    els.examplesList.innerHTML = "";
    if (!examples.length) {
      els.examplesList.innerHTML = `<p class="empty-hint">Nenhum exemplo disponível.</p>`;
      return;
    }
    for (const example of examples) {
      const item = document.createElement("div");
      item.className = "saved-item";
      item.textContent = example.title;
      item.addEventListener("click", () => {
        const template = blankTemplate();
        template.name = example.title;
        template.description = example.description || "";
        template.groups = ["Templates/Examples"];
        template.items = (example.items || []).map((i) => ({ ...i, id: uid("item") }));
        template.triggers = (example.triggers || []).map((t) => ({ ...t, id: uid("trig") }));
        template.macros = (example.macros || []).map((m) => ({ ...m, id: uid("macro") }));
        setTemplate(template);
        toast(`Exemplo ${example.title} carregado`);
      });
      els.examplesList.appendChild(item);
    }
  }

  function renderSaved() {
    els.savedList.innerHTML = "";
    if (!state.saved.length) {
      els.savedList.innerHTML = `<p class="empty-hint">Nenhum template salvo ainda.</p>`;
      return;
    }
    for (const tpl of state.saved) {
      const item = document.createElement("div");
      item.className = "saved-item" + (tpl.id === state.template.id ? " active" : "");
      item.textContent = tpl.name || "(sem nome)";
      item.addEventListener("click", async () => {
        try {
          const data = await api(`/api/templates/${tpl.id}`);
          setTemplate(data.template);
          toast("Template carregado");
        } catch (err) {
          toast(err.message, true);
        }
      });
      els.savedList.appendChild(item);
    }
  }

  async function loadSaved() {
    try {
      const data = await api("/api/templates");
      state.saved = data.templates || [];
      renderSaved();
    } catch (err) {
      toast(err.message, true);
    }
  }

  async function saveTemplate() {
    readInputs();
    const id = state.template.id;
    try {
      let data;
      if (state.saved.some((t) => t.id === id)) {
        data = await api(`/api/templates/${id}`, {
          method: "PUT",
          body: JSON.stringify(state.template),
        });
      } else {
        data = await api("/api/templates", {
          method: "POST",
          body: JSON.stringify(state.template),
        });
      }
      setTemplate(data.template);
      await loadSaved();
      toast("Template salvo");
    } catch (err) {
      toast(err.message, true);
    }
  }

  function downloadExport(format) {
    readInputs();
    const url = `/api/export?format=${format}`;
    fetch(url, { method: "POST", body: JSON.stringify(state.template), headers: { "Content-Type": "application/json" } })
      .then((r) => {
        if (!r.ok) throw new Error("Falha ao exportar");
        return r.blob();
      })
      .then((blob) => {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `${state.template.name || "template"}.${format}`;
        a.click();
        URL.revokeObjectURL(a.href);
        toast(`Exportado em ${format.toUpperCase()}`);
      })
      .catch((err) => toast(err.message, true));
  }

  function wireEvents() {
    document.getElementById("tpl-name").addEventListener("input", () => (state.template.name = document.getElementById("tpl-name").value));
    document.getElementById("tpl-description").addEventListener("input", () => (state.template.description = document.getElementById("tpl-description").value));
    document.getElementById("tpl-version").addEventListener("change", (e) => (state.template.version = e.target.value));
    document.getElementById("tpl-groups").addEventListener("input", (e) =>
      (state.template.groups = e.target.value.split(",").map((s) => s.trim()).filter(Boolean))
    );

    document.querySelectorAll(".palette-item").forEach((el) => {
      el.addEventListener("click", () => addBlock(el.dataset.type));
      el.addEventListener("dragstart", (e) => e.dataTransfer.setData("text/plain", el.dataset.type));
    });

    els.canvas.addEventListener("dragover", (e) => {
      e.preventDefault();
      els.canvas.classList.add("drag-over");
    });
    els.canvas.addEventListener("dragleave", () => els.canvas.classList.remove("drag-over"));
    els.canvas.addEventListener("drop", (e) => {
      e.preventDefault();
      els.canvas.classList.remove("drag-over");
      const payload = e.dataTransfer.getData("text/plain");
      if (!payload) return;
      const existing = findNode(payload);
      if (existing) {
        state.selectedId = existing.id;
        render();
        return;
      }
      addBlock(payload);
    });

    document.getElementById("save-template").addEventListener("click", saveTemplate);
    document.getElementById("new-template").addEventListener("click", () => {
      setTemplate(blankTemplate());
      toast("Novo template iniciado");
    });

    document.getElementById("export-menu-btn").addEventListener("click", (e) => {
      e.stopPropagation();
      els.exportMenu.classList.toggle("hidden");
    });
    document.querySelectorAll("[data-export]").forEach((btn) =>
      btn.addEventListener("click", () => {
        els.exportMenu.classList.add("hidden");
        downloadExport(btn.dataset.export);
      })
    );
    document.addEventListener("click", () => els.exportMenu.classList.add("hidden"));
  }

  wireEvents();
  setTemplate(blankTemplate());
  loadBaseTemplates();
  loadExamples();
  loadSaved();
})();
