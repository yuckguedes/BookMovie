/** Minha lista: números da pessoa e as obras por status (/minha-lista?status=quero&pagina=2). */

import { api, query } from "../core/api.js";
import { $, h, setTitle } from "../core/dom.js";
import { KIND, KIND_BY_SLUG, SLUG_BY_STATUS, STATUS_BY_SLUG, STATUSES, statusLabel } from "../core/labels.js";
import { replaceUrl } from "../core/router.js";
import { setKind, state } from "../core/state.js";
import { cardsOrEmpty, loadError, skeletonCards } from "../components/cards.js";
import { pager } from "../components/pager.js";
import { openAuth } from "../features/auth.js";

const PER_PAGE = 24;

function listUrl({ kind, status, page }) {
  const p = new URLSearchParams();
  if (kind) p.set("tipo", KIND[kind].slug);
  if (status) p.set("status", SLUG_BY_STATUS[status]);
  if (page > 1) p.set("pagina", String(page));
  const text = p.toString();
  return `/minha-lista${text ? `?${text}` : ""}`;
}

function loginWall() {
  return h("div", { class: "login-wall" },
    h("h2", {}, "Sua lista de filmes e livros"),
    h("p", {}, "Entre na sua conta para guardar o que quer ver ou ler, marcar o que já terminou e dar suas notas."),
    h("div", { class: "actions" },
      h("button", { class: "btn primary", type: "button", onclick: () => openAuth("login") }, "Entrar"),
      h("button", { class: "btn ghost", type: "button", onclick: () => openAuth("register") }, "Criar conta")));
}

const stat = (value, label) => h("div", { class: "stat" }, h("strong", {}, value), h("span", {}, label));

export async function renderList(ctx) {
  setTitle("Minha lista");
  const params = ctx.query;
  const kind = params.has("tipo") ? (KIND_BY_SLUG[params.get("tipo")] ?? "") : state.kind;
  if (kind !== state.kind) setKind(kind, { rerender: false });
  const status = STATUS_BY_SLUG[params.get("status")] || "";
  const page = Math.max(1, Number.parseInt(params.get("pagina"), 10) || 1);
  replaceUrl(listUrl({ kind, status, page }));

  const app = $("#app");
  const head = h("div", { class: "page-head" }, h("h1", {}, "Minha lista"),
    state.user
      ? h("a", { class: "btn small ghost", href: `/perfil/${encodeURIComponent(state.user.username)}` }, "Meu perfil e retrospectiva")
      : null);
  if (!state.user) {
    app.replaceChildren(head, loginWall());
    return;
  }

  const body = h("div", { "aria-live": "polite" }, h("div", { class: "grid" }, skeletonCards(12)));
  if (!ctx.soft) app.replaceChildren(head, body);

  let stats, data;
  try {
    const filter = status ? { status } : { mine: 1 };
    [stats, data] = await Promise.all([
      api(`/me/stats${query({ kind })}`),
      api(`/works${query({ ...filter, kind, sort: "title", order: "asc", page, per_page: PER_PAGE })}`),
    ]);
  } catch (err) {
    if (!ctx.isCurrent()) return;
    if (err.status !== 401) body.replaceChildren(loadError(err.message));
    if (ctx.soft) app.replaceChildren(head, body);
    return;
  }
  if (!ctx.isCurrent()) return;

  const total = Object.values(stats.by_status).reduce((a, b) => a + b, 0);
  const doneStats = kind
    ? [stat(stats.by_status.done, KIND[kind].doneStat)]
    : [stat(stats.by_kind.movie.done, KIND.movie.doneStat), stat(stats.by_kind.book.done, KIND.book.doneStat)];
  const tab = (value, label, count) =>
    h("a", {
      class: "btn small ghost",
      href: listUrl({ kind, status: value, page: 1 }),
      "aria-current": status === value ? "true" : "false",
    }, `${label} (${count})`);
  const empty = status
    ? `Nada em “${statusLabel(kind, status)}”.`
    : "Sua lista está vazia. Abra um filme ou livro e adicione à lista.";
  const nav = pager(data, (p) => listUrl({ kind, status, page: p }));

  body.replaceChildren(
    h("div", { class: "stats-row" },
      ...doneStats,
      stat(stats.by_status.want, "na lista"),
      stat(stats.rated, "avaliados"),
      stat(stats.average_rating != null ? `★ ${stats.average_rating.toFixed(1)}` : "—", "sua nota média")),
    h("nav", { class: "list-tabs", "aria-label": "Filtrar por status" },
      tab("", "Todos", total),
      ...STATUSES.map((s) => tab(s, statusLabel(kind, s), stats.by_status[s]))),
    h("div", { class: "grid" }, cardsOrEmpty(data.items, empty)),
    ...(nav ? [nav] : [])); // replaceChildren(null) escreveria "null" na tela
  if (ctx.soft) app.replaceChildren(head, body);
}
