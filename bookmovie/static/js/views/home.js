/** Início: destaque rotativo e prateleiras (em cartaz, em breve, livros em alta…). */

import { api, query } from "../core/api.js";
import { $, h, setTitle } from "../core/dom.js";
import { KIND } from "../core/labels.js";
import { state } from "../core/state.js";
import { cardsOrEmpty, loadError, shelf } from "../components/cards.js";
import { renderHero, stopHero } from "../components/hero.js";
import { booksEmptyState, openAdd } from "../features/editor.js";
import { syncStaleLists } from "../features/sync.js";

const SHELF_SIZE = 20;
const BOOKS_EMPTY = Symbol("livros");

/** Prateleiras para o tipo selecionado. `href` leva ao catálogo já filtrado. */
function shelvesFor(kind) {
  const theaters = {
    title: "Em cartaz", href: "/catalogo?tipo=filme&mostrar=em-cartaz",
    params: { kind: "movie", in_theaters: 1, sort: "year", order: "desc" },
    empty: "Nenhum filme em cartaz no momento.",
  };
  const soon = {
    title: "Em breve nos cinemas", href: "/catalogo?tipo=filme&mostrar=em-breve",
    params: { kind: "movie", coming_soon: 1, sort: "release_date", order: "asc" },
    empty: "Nenhuma estreia anunciada para os próximos dias.",
  };
  const trending = {
    title: kind ? "Em alta esta semana" : "Livros em alta", href: "/catalogo?tipo=livro&mostrar=em-alta",
    params: { kind: "book", trending: 1, sort: "trending_rank", order: "asc" },
    empty: BOOKS_EMPTY,
  };
  const releases = {
    title: kind ? "Lançamentos recentes" : "Lançamentos em filmes", href: "/catalogo?tipo=filme&ordem=mais-novos",
    params: { kind: "movie", released: 1, sort: "release_date", order: "desc" },
    empty: "Nenhum filme no catálogo ainda.",
  };
  const recentBooks = {
    title: "Adicionados recentemente", href: "/catalogo?tipo=livro",
    params: { kind: "book", sort: "id", order: "desc" },
    empty: BOOKS_EMPTY,
  };
  const classics = {
    title: "Clássicos", href: "/catalogo?tipo=livro&ordem=mais-antigos",
    params: { kind: "book", sort: "year", order: "asc" },
    empty: BOOKS_EMPTY,
  };
  const top = {
    title: "Mais bem avaliados", href: `/catalogo?${kind ? `tipo=${KIND[kind].slug}&` : ""}ordem=melhor-avaliados`,
    params: { kind, sort: "rating", order: "desc" },
    empty: "Ainda não há notas. Avalie e apareça aqui!",
    ratedOnly: true,
  };
  if (kind === "movie") return [theaters, soon, releases, top];
  if (kind === "book") return [trending, recentBooks, top, classics];
  return [theaters, soon, trending, releases, top];
}

function welcome(kind) {
  const books = kind === "book";
  return h("div", { class: "hero-slide active" },
    h("div", { class: "hero-content" },
      h("span", { class: "kicker" }, "Bem-vindo"),
      h("h2", {}, books ? "Sua estante de livros" : "Seu catálogo de filmes e livros"),
      h("p", {}, books
        ? "Busque livros no Open Library e monte sua estante: o que quer ler, o que está lendo e o que já leu."
        : "Busque filmes no TMDB e livros no Open Library para começar."),
      h("div", { class: "actions" },
        h("button", { class: "btn primary", type: "button", onclick: () => openAdd("search", books ? "openlibrary" : undefined) },
          books ? "📖 Buscar livros" : "+ Adicionar"))));
}

export async function renderHome(ctx) {
  setTitle(null);
  const kind = state.kind;
  const defs = shelvesFor(kind);
  const hero = h("section", { class: "hero loading", "aria-roledescription": "carrossel", "aria-label": "Destaques" },
    h("div", { class: "skeleton" }));
  const shelves = defs.map((def) => shelf({ title: def.title, href: def.href }));
  const nodes = [h("h1", { class: "visually-hidden" }, "BookMovie: filmes e livros"), hero, ...shelves.map((s) => s.el)];
  const app = $("#app");
  if (!ctx.soft) app.replaceChildren(...nodes);
  ctx.onLeave(stopHero);

  const results = await Promise.all(
    defs.map((def) => api(`/works${query({ ...def.params, page: 1, per_page: SHELF_SIZE })}`).then((d) => d.items, () => null))
  );
  if (!ctx.isCurrent()) return;

  defs.forEach((def, i) => {
    let items = results[i];
    if (items === null) {
      shelves[i].fill([loadError("Não foi possível carregar esta lista agora.")]);
      return;
    }
    if (def.ratedOnly) items = items.filter((w) => w.avg_rating != null);
    shelves[i].fill(cardsOrEmpty(items, def.empty === BOOKS_EMPTY ? booksEmptyState() : def.empty));
  });

  // Destaque: filmes em cartaz com imagem larga; na aba Livros, os livros em alta
  let featured = results[0] || [];
  if (kind !== "book") {
    const wide = featured.filter((w) => w.backdrop_url);
    if (wide.length) featured = wide;
  }
  if (!featured.length) featured = results.filter(Boolean).flat().slice(0, 1);
  renderHero(hero, featured.slice(0, 6), welcome(kind));

  if (ctx.soft) app.replaceChildren(...nodes);
  syncStaleLists();
}
