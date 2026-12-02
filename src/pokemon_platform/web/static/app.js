/* Utilitários compartilhados pelas páginas (sem dependências além do Chart.js).
 *
 * - esc / badge: HTML seguro e etiqueta colorida de tipo.
 * - debounce: espera o usuário parar de digitar antes de refiltrar.
 * - urlState: lê/grava os filtros na URL (links compartilháveis, botão voltar).
 * - chips: grupo de botões liga/desliga (seleção múltipla).
 * - DataTable: tabela gerada em JS com ordenação por coluna e "mostrar mais".
 * - makeSortable: ordenação por clique em tabelas já montadas pelo servidor.
 */
const TYPE_PT = window.TYPE_PT || {};
const TYPE_COLORS = window.TYPE_COLORS || {};

function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, c =>
    ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
}

function badge(t) {
  return t ? `<span class="type" style="background:${TYPE_COLORS[t] || "#888"}">${esc(TYPE_PT[t] || t)}</span>` : "";
}

function debounce(fn, ms = 150) {
  let id;
  return (...a) => { clearTimeout(id); id = setTimeout(() => fn(...a), ms); };
}

/* Remove acentos e caixa: "Elétrico" casa com "eletrico". */
function norm(s) {
  return String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

const urlState = {
  get(key, fallback = "") { return new URLSearchParams(location.search).get(key) ?? fallback; },
  list(key) { return this.get(key).split(",").filter(Boolean); },
  /* Grava só valores preenchidos; listas viram "a,b". replaceState: não polui o histórico. */
  set(obj) {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(obj)) {
      const val = Array.isArray(v) ? v.join(",") : v;
      if (val !== "" && val != null && val !== false) p.set(k, val === true ? "1" : val);
    }
    const qs = p.toString();
    history.replaceState(null, "", location.pathname + (qs ? "?" + qs : ""));
  },
};

/* Grupo de chips. options: [{value, label, color?}]. Retorna {get, set}. */
function chips(el, options, onChange, selected = []) {
  const sel = new Set(selected.map(String));
  el.classList.add("chips");
  el.innerHTML = options.map(o =>
    `<button type="button" class="chip" data-v="${esc(o.value)}"` +
    (o.color ? ` style="--c:${o.color}"` : "") + `>${esc(o.label)}</button>`).join("");
  const paint = () => el.querySelectorAll(".chip").forEach(b => b.classList.toggle("on", sel.has(b.dataset.v)));
  el.addEventListener("click", e => {
    const b = e.target.closest(".chip");
    if (!b) return;
    sel.has(b.dataset.v) ? sel.delete(b.dataset.v) : sel.add(b.dataset.v);
    paint(); onChange();
  });
  paint();
  return {
    get: () => [...sel],
    set: vals => { sel.clear(); vals.forEach(v => sel.add(String(v))); paint(); },
  };
}

function typeChips(el, onChange, selected) {
  const byName = Object.keys(TYPE_COLORS).sort((a, b) => (TYPE_PT[a] || a).localeCompare(TYPE_PT[b] || b, "pt-BR"));
  return chips(el, byName.map(t => ({value: t, label: TYPE_PT[t] || t, color: TYPE_COLORS[t]})),
               onChange, selected);
}

/* Compara números antes de texto; vazios sempre no fim. */
function cmp(a, b) {
  const ea = a === null || a === undefined || a === "", eb = b === null || b === undefined || b === "";
  if (ea || eb) return ea - eb;
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b), "pt-BR", {numeric: true});
}

/* Tabela ordenável. columns: [{key, label, render?(row), value?(row), num?, cls?}].
 * Clique no cabeçalho ordena; clique de novo inverte. Valores vazios ficam no fim. */
class DataTable {
  constructor(el, columns, {sort = null, desc = false, pageSize = 100, empty = "Nada encontrado."} = {}) {
    Object.assign(this, {el, columns, sort, desc, pageSize, empty, rows: [], shown: pageSize});
    el.innerHTML = `<div class="scroll"><table class="data"><thead><tr></tr></thead><tbody></tbody></table></div>
      <div class="more"><span class="muted"></span><button type="button" class="ghost">Mostrar mais</button></div>`;
    this.thead = el.querySelector("thead tr");
    this.tbody = el.querySelector("tbody");
    this.info = el.querySelector(".more span");
    this.btn = el.querySelector(".more button");
    this.btn.onclick = () => { this.shown += this.pageSize; this.draw(); };
    this.thead.onclick = e => {
      const th = e.target.closest("th[data-k]");
      if (!th) return;
      const col = this.columns.find(c => c.key === th.dataset.k);
      if (this.sort === col.key) this.desc = !this.desc;
      else { this.sort = col.key; this.desc = !!col.num; }  // números começam do maior
      this.draw();
    };
  }
  setRows(rows) { this.rows = rows; this.shown = this.pageSize; this.draw(); }
  value(row, col) { return col.value ? col.value(row) : row[col.key]; }
  draw() {
    this.thead.innerHTML = this.columns.map(c => {
      const arrow = c.key === this.sort ? (this.desc ? " ▼" : " ▲") : "";
      return c.nosort ? `<th>${c.label}</th>` : `<th data-k="${c.key}" class="sortable${c.num ? " num" : ""}">${c.label}${arrow}</th>`;
    }).join("");
    let rows = this.rows;
    const col = this.columns.find(c => c.key === this.sort);
    if (col) {
      rows = [...rows].sort((a, b) => {
        const va = this.value(a, col), vb = this.value(b, col);
        const empty = (va == null || va === "") - (vb == null || vb === "");
        return empty || (this.desc ? -cmp(va, vb) : cmp(va, vb));
      });
    }
    const page = rows.slice(0, this.shown);
    this.tbody.innerHTML = page.length ? page.map(r => "<tr>" + this.columns.map(c =>
      `<td class="${c.cls || ""}${c.num ? " num" : ""}">${c.render ? c.render(r) : esc(r[c.key] ?? "-")}</td>`).join("") + "</tr>").join("")
      : `<tr><td colspan="${this.columns.length}" class="muted">${this.empty}</td></tr>`;
    this.info.textContent = `${page.length} de ${rows.length}`;
    this.btn.hidden = rows.length <= this.shown;
  }
}

/* Ordenação em tabelas renderizadas no servidor (<table class="sortable">).
 * Usa data-sort da célula quando existir; senão o texto (número se possível). */
function makeSortable(table) {
  const ths = [...table.tHead.rows[0].cells];
  ths.forEach((th, i) => {
    th.classList.add("sortable");
    th.dataset.label = th.textContent;
    th.onclick = () => {
      const desc = th.dataset.dir !== "desc";
      ths.forEach(h => { delete h.dataset.dir; h.textContent = h.dataset.label; });
      th.dataset.dir = desc ? "desc" : "asc";
      th.textContent = th.dataset.label + (desc ? " ▼" : " ▲");
      const key = tr => {
        const td = tr.cells[i], raw = td.dataset.sort ?? td.innerText.trim();
        const n = parseFloat(raw.replace(",", "."));
        return raw === "" || raw === "-" ? null : (isNaN(n) || !/^-?[\d.,]+%?$/.test(raw) ? raw : n);
      };
      const body = table.tBodies[0];
      [...body.rows].sort((a, b) => {
        const ka = key(a), kb = key(b);
        if (ka === null || kb === null) return (ka === null) - (kb === null);
        return desc ? -cmp(ka, kb) : cmp(ka, kb);
      }).forEach(tr => body.appendChild(tr));
    };
  });
}

document.addEventListener("DOMContentLoaded", () => document.querySelectorAll("table.sortable").forEach(makeSortable));
