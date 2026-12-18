/**
 * Catálogo com filtros. Os filtros ficam no endereço, em português, para dar para
 * compartilhar ou voltar: /catalogo?tipo=filme&genero=Drama&ano=2024&mostrar=em-cartaz&ordem=titulo&pagina=2
 */

import { api, query } from "../core/api.js";
import { $, debounce, h, setTitle } from "../core/dom.js";
import { DEFAULT_SORT, KIND, KIND_BY_SLUG, SHOWS, SORTS } from "../core/labels.js";
import { replaceUrl } from "../core/router.js";
import { setKind, state } from "../core/state.js";
import { cardsOrEmpty, loadError, skeletonCards } from "../components/cards.js";
import { pager } from "../components/pager.js";
import { booksEmptyState, openAdd } from "../features/editor.js";

const PER_PAGE = 24;
const YEAR_RE = /^-?\d{1,4}$/;

const defaultSortFor = (show) => (show ? SHOWS[show].sort : DEFAULT_SORT);

/** Filtros a partir do endereço. Sem ?tipo=, vale o tipo escolhido no topo. */
function readFilters(params) {
  const kind = params.has("tipo") ? (KIND_BY_SLUG[params.get("tipo")] ?? "") : state.kind;
  let show = params.get("mostrar") || "";
  if (!SHOWS[show]?.kinds.includes(kind)) show = "";
  const sort = SORTS[params.get("ordem")] ? params.get("ordem") : defaultSortFor(show);
  const year = YEAR_RE.test(params.get("ano") || "") ? params.get("ano") : "";
  const page = Math.max(1, Number.parseInt(params.get("pagina"), 10) || 1);
  return { kind, q: (params.get("busca") || "").trim(), genre: params.get("genero") || "", year, show, sort, page };
}

function catalogUrl(f) {
  const p = new URLSearchParams();
  if (f.kind) p.set("tipo", KIND[f.kind].slug);
  if (f.q) p.set("busca", f.q);
  if (f.genre) p.set("genero", f.genre);
  if (f.year) p.set("ano", f.year);
  if (f.show) p.set("mostrar", f.show);
  if (f.sort !== defaultSortFor(f.show)) p.set("ordem", f.sort);
  if (f.page > 1) p.set("pagina", String(f.page));
  const text = p.toString();
  return `/catalogo${text ? `?${text}` : ""}`;
}

function apiParams(f) {
  const { sort, order } = SORTS[f.sort];
  const params = { kind: f.kind, q: f.q, genre: f.genre, year: f.year, sort, order, page: f.page, per_page: PER_PAGE };
  if (f.show) params[SHOWS[f.show].param] = 1;
  return params;
}

export async function renderCatalog(ctx) {
  let f = readFilters(ctx.query);
  if (f.kind !== state.kind) setKind(f.kind, { rerender: false });
  replaceUrl(catalogUrl(f));
  $("#search").value = f.q;

  const title = h("h1", {}, "Catálogo");
  const genre = h("select", { "aria-label": "Gênero" }, h("option", { value: "" }, "Todos os gêneros"));
  const year = h("input", { type: "number", inputmode: "numeric", placeholder: "Ano", "aria-label": "Ano", value: f.year });
  const sort = h("select", { "aria-label": "Ordenar por" },
    Object.entries(SORTS).map(([slug, s]) => h("option", { value: slug }, s.label)));
  const show = h("select", { "aria-label": "Mostrar" },
    h("option", { value: "" }, "Todo o catálogo"),
    Object.entries(SHOWS).filter(([, s]) => s.kinds.includes(f.kind)).map(([slug, s]) => h("option", { value: slug }, s.label)));
  const chip = h("span", { class: "chip", hidden: true });
  const grid = h("div", { class: "grid", "aria-live": "polite" }, skeletonCards(12));
  const pagerBox = h("div");
  const nodes = [
    h("div", { class: "page-head" }, title,
      h("button", { class: "btn primary", type: "button", onclick: () => openAdd() }, "+ Adicionar")),
    h("div", { class: "filters" }, genre, year, sort, show, chip),
    grid,
    pagerBox,
  ];

  let seq = 0;
  async function load({ skeleton }) {
    const mySeq = ++seq;
    title.textContent = f.show ? SHOWS[f.show].label : f.kind ? KIND[f.kind].many : "Catálogo";
    setTitle(f.q ? `Busca: ${f.q}` : title.textContent);
    sort.value = f.sort;
    show.value = f.show;
    chip.hidden = !f.q;
    chip.replaceChildren(`Busca: “${f.q}”`,
      h("button", { type: "button", "aria-label": "Limpar busca", onclick: () => change({ q: "" }) }, "✕"));
    if (skeleton) grid.replaceChildren(...skeletonCards(12));

    let stats, data;
    try {
      [stats, data] = await Promise.all([
        api(`/works/stats${query({ kind: f.kind })}`),
        api(`/works${query(apiParams(f))}`),
      ]);
    } catch (err) {
      if (mySeq === seq && ctx.isCurrent()) {
        grid.replaceChildren(loadError(err.message));
        pagerBox.replaceChildren();
      }
      return;
    }
    if (mySeq !== seq || !ctx.isCurrent()) return;

    const genres = Object.keys(stats.by_genre).sort((a, b) => a.localeCompare(b, "pt-BR"));
    if (f.genre && !genres.includes(f.genre)) genres.unshift(f.genre); // gênero do endereço continua visível
    genre.replaceChildren(h("option", { value: "" }, "Todos os gêneros"), ...genres.map((g) => h("option", { value: g }, g)));
    genre.value = f.genre;

    const noFilters = !f.q && !f.genre && !f.year && !f.show;
    const empty = f.kind === "book" && noFilters ? booksEmptyState() : "Nada encontrado com esses filtros.";
    grid.replaceChildren(...cardsOrEmpty(data.items, empty));
    const nav = pager(data, (page) => catalogUrl({ ...f, page }));
    pagerBox.replaceChildren(...(nav ? [nav] : []));
  }

  /** Muda um filtro: atualiza o endereço (sem criar entrada no histórico) e recarrega a grade. */
  function change(changes) {
    if (!ctx.isCurrent()) return;
    f = { ...f, ...changes, page: 1 };
    if ("show" in changes) f.sort = defaultSortFor(f.show);
    replaceUrl(catalogUrl(f));
    if ("q" in changes) $("#search").value = f.q;
    load({ skeleton: true });
  }

  genre.addEventListener("change", () => change({ genre: genre.value }));
  year.addEventListener("input", debounce(() => {
    const value = year.value.trim();
    change({ year: YEAR_RE.test(value) ? value : "" });
  }, 400));
  sort.addEventListener("change", () => change({ sort: sort.value }));
  show.addEventListener("change", () => change({ show: show.value }));

  const app = $("#app");
  if (!ctx.soft) app.replaceChildren(...nodes);
  await load({ skeleton: false });
  if (ctx.soft && ctx.isCurrent()) app.replaceChildren(...nodes);
}
