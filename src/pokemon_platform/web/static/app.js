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

/* Endereço de um recurso da API. No servidor: /api/pokemon/6. Na versão estática
 * (GitHub Pages, sem Python) os mesmos dados foram gravados como arquivos .json:
 * <BASE>/api/pokemon/6.json. As páginas chamam sempre api("pokemon/6"). */
function api(path) {
  return window.STATIC_SITE ? `${window.BASE}/api/${path}.json` : `/api/${path}`;
}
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

/* Árvore de evolução. Recebe os nós "planos" de uma cadeia (Repository.evolution_nodes:
 * cada espécie com `de` = espécie anterior e `condicao`) e desenha da esquerda para a
 * direita, abrindo um galho para cada evolução possível (ex.: Eevee -> 8 galhos).
 * focusId destaca o caminho da base até o Pokémon atual (inclusive formas). */
function evoTree(nodes, {focusId = null, showForms = true, compact = false} = {}) {
  const bySpecies = new Map(nodes.map(n => [n.especie, {...n, kids: []}]));
  const roots = [];
  bySpecies.forEach(n => (n.de && bySpecies.has(n.de) ? bySpecies.get(n.de).kids.push(n) : roots.push(n)));
  // caminho até o foco (a espécie do foco e todas as anteriores)
  const path = new Set();
  const focus = [...bySpecies.values()].find(n => n.id === focusId || n.formas.some(f => f.id === focusId));
  for (let n = focus; n; n = n.de ? bySpecies.get(n.de) : null) path.add(n.especie);

  const card = n => `<a class="evo-card ${path.has(n.especie) ? "on" : ""} ${n.id === focusId ? "me" : ""}" href="/pokemon/${n.id}">
      <img src="${esc(n.s)}" alt="" loading="lazy"><b>${esc(n.n)}</b>
      <span class="types">${badge(n.t1)}${badge(n.t2)}</span>
      ${compact ? "" : `<span class="muted small">Total ${n.total}</span>`}</a>` +
    (showForms && n.formas.length ? `<div class="evo-forms">${n.formas.map(f =>
      `<a class="evo-form ${f.id === focusId ? "me" : ""}" href="/pokemon/${f.id}" title="${esc(f.n)} · forma da Ger. ${f.fg}">
        <img src="${esc(f.s)}" alt="" loading="lazy"><span>${esc(f.n)}</span></a>`).join("")}</div>` : "");
  const branch = n => `<div class="evo-branch"><div class="evo-node">${card(n)}</div>` +
    (n.kids.length ? `<div class="evo-kids">${n.kids.map(k => `<div class="evo-kid ${path.has(k.especie) ? "on" : ""}">
        <div class="evo-arrow"><span>${esc(k.condicao || "?")}</span></div>${branch(k)}</div>`).join("")}</div>` : "") + "</div>";
  return roots.map(branch).join("");
}

/* Fórmula oficial dos atributos (geração 3 em diante).
 * HP   = floor((2*B + IV + floor(EV/4)) * N / 100) + N + 10
 * Outro = floor((floor((2*B + IV + floor(EV/4)) * N / 100) + 5) * natureza)   (natureza: 1,1 / 0,9 / 1) */
const STAT_KEYS = ["hp", "attack", "defense", "special-attack", "special-defense", "speed"];
function calcStats(base, {level = 50, ivs = [31, 31, 31, 31, 31, 31], evs = [0, 0, 0, 0, 0, 0], nature = null} = {}) {
  return base.map((b, i) => {
    const core = Math.floor((2 * b + ivs[i] + Math.floor(evs[i] / 4)) * level / 100);
    if (i === 0) return b === 1 ? 1 : core + level + 10;          // Shedinja sempre tem 1 de HP
    const mult = nature && nature.increased_stat === STAT_KEYS[i] ? 1.1
      : nature && nature.decreased_stat === STAT_KEYS[i] ? 0.9 : 1;
    return Math.floor((core + 5) * mult);
  });
}
