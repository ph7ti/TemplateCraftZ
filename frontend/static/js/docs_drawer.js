import { api, escapeHtml } from "./api.js";
import { state } from "./state.js";

let activeCategory = "all";

export async function loadDocsForVersion(version) {
  try {
    const data = await api(`/docs?version=${encodeURIComponent(version || "7.0")}`);
    state.docs = data.topics || [];
    renderDocsDrawer();
  } catch {
    state.docs = [];
  }
}

export function openDocsDrawer(topicId = "") {
  const drawer = document.getElementById("docs-drawer");
  if (!drawer) return;
  drawer.classList.remove("hidden");
  if (topicId) {
    activeCategory = "all";
    renderDocsDrawer(topicId);
  } else {
    renderDocsDrawer();
  }
}

export function closeDocsDrawer() {
  document.getElementById("docs-drawer")?.classList.add("hidden");
}

export function renderDocsDrawer(highlightTopicId = "") {
  const listEl = document.getElementById("docs-list");
  const verBadge = document.getElementById("docs-version-badge");
  if (!listEl) return;
  if (verBadge) verBadge.textContent = `Zabbix ${state.template.version || "7.0"}`;

  const categories = [
    ["all", "Todos"],
    ["anti-fadiga", "Anti-Fadiga"],
    ["triggers", "Triggers"],
    ["itens", "Itens"],
    ["nao-tradicional", "Fora do Padrão"],
    ["boas-praticas", "Macros"],
    ["lld", "LLD"],
  ];

  const tabsEl = document.getElementById("docs-category-tabs");
  if (tabsEl) {
    tabsEl.innerHTML = categories
      .map(
        ([id, label]) =>
          `<button type="button" class="pill-btn ${activeCategory === id ? "active" : ""}" data-doc-cat="${id}">${label}</button>`
      )
      .join("");
    tabsEl.querySelectorAll("[data-doc-cat]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeCategory = btn.dataset.docCat;
        renderDocsDrawer();
      });
    });
  }

  const items = state.docs.filter((d) => activeCategory === "all" || d.category === activeCategory);
  listEl.innerHTML = items
    .map(
      (d) => `
      <article class="doc-card ${highlightTopicId === d.id ? "highlighted" : ""}" data-doc-id="${escapeHtml(d.id)}">
        <div class="doc-card-head">
          <span class="doc-cat">${escapeHtml(d.category)}</span>
          <a href="${escapeHtml(d.url)}" target="_blank" rel="noopener noreferrer" class="doc-link">Doc Oficial ${escapeHtml(d.version)} ↗</a>
        </div>
        <h3>${escapeHtml(d.title)}</h3>
        <p>${escapeHtml(d.summary)}</p>
        <p class="doc-meta"><strong>Quando usar:</strong> ${escapeHtml(d.when_to_use)}</p>
        <pre class="doc-example">${escapeHtml(d.example)}</pre>
        <p class="doc-tip"><strong>Dica prática:</strong> ${escapeHtml(d.tip)}</p>
      </article>`
    )
    .join("");

  if (highlightTopicId) {
    const target = listEl.querySelector(`[data-doc-id="${highlightTopicId}"]`);
    target?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
}
