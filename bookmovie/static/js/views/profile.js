/**
 * Perfil público (/perfil/<nome>?ano=2026): números da pessoa, retrospectiva do ano
 * (mês a mês, gêneros, melhores notas e tudo o que concluiu), favoritos, concluídos
 * recentemente e as últimas resenhas.
 */

import { api } from "../core/api.js";
import { $, h, setTitle } from "../core/dom.js";
import { MONTHS, plural } from "../core/format.js";
import { KIND } from "../core/labels.js";
import { replaceUrl } from "../core/router.js";
import { state } from "../core/state.js";
import { card, cover, loadError, shelf, skeletonCards, workUrl } from "../components/cards.js";
import { formatWhen, profileUrl, reviewText } from "../features/reviews.js";

const stat = (value, label) => h("div", { class: "stat" }, h("strong", {}, value), h("span", {}, label));
const score = (rating) => `★ ${Number.isInteger(rating) ? rating : rating.toFixed(1)}`;

function notFound() {
  return h("section", { class: "not-found" },
    h("h1", {}, "Usuário não encontrado"),
    h("p", {}, "Confira o nome no endereço."),
    h("a", { class: "btn primary", href: "/" }, "Ir para o início"));
}

function skeleton() {
  return h("div", { "aria-busy": "true" },
    h("div", { class: "profile-head" }, h("div", { class: "skeleton avatar big" }),
      h("div", { class: "work-info" }, h("div", { class: "skeleton title" }), h("div", { class: "skeleton line short" }))),
    h("div", { class: "grid" }, skeletonCards(6)));
}

/** "ana viu 3 filmes e leu 1 livro" (ou "você viu…") */
function summary(who, byKind) {
  const parts = [];
  if (byKind.movie) parts.push(`viu ${plural(byKind.movie, "filme", "filmes")}`);
  if (byKind.book) parts.push(`leu ${plural(byKind.book, "livro", "livros")}`);
  return `${who} ${parts.join(" e ")}`;
}

function monthChart(months) {
  const totals = months.movie.map((n, i) => n + months.book[i]);
  const max = Math.max(1, ...totals);
  const described = totals.map((n, i) => (n ? `${MONTHS[i]}: ${n}` : null)).filter(Boolean).join(", ");
  return h("div", { class: "month-chart", role: "img", "aria-label": `Obras concluídas por mês. ${described}.` },
    MONTHS.map((name, i) => {
      const bar = (kind) => {
        const el = h("span", { class: `bar ${kind}` });
        el.style.height = `${(months[kind][i] / max) * 100}%`;
        return el;
      };
      return h("div", { class: "month", title: `${name}: ${months.movie[i]} filme(s), ${months.book[i]} livro(s)` },
        h("span", { class: "month-total" }, totals[i] || ""),
        h("span", { class: "bars" }, bar("book"), bar("movie")),
        h("span", { class: "month-name" }, name));
    }));
}

function genreBars(genres) {
  const max = Math.max(1, ...genres.map((g) => g.count));
  return h("ol", { class: "genre-bars" }, genres.map((g) => {
    const fill = h("span", { class: "fill" });
    fill.style.width = `${(g.count / max) * 100}%`;
    return h("li", {}, h("span", { class: "genre-name" }, g.genre), h("span", { class: "track" }, fill),
      h("span", { class: "genre-count" }, g.count));
  }));
}

/** Cartão da obra com uma linha extra (a nota dessa pessoa ou quando concluiu). */
const noteCard = (item, note) => card(item.work, { note });

function reviewItem(item) {
  const work = item.work;
  return h("article", { class: "review with-work" },
    h("a", { class: "review-cover", href: workUrl(work), tabindex: "-1", "aria-hidden": "true" }, cover(work, { badges: false })),
    h("div", {},
      h("header", {},
        h("a", { class: "review-work", href: workUrl(work) }, work.title),
        item.rating != null ? h("span", { class: "review-score" }, score(item.rating)) : null,
        h("time", { class: "muted", datetime: item.reviewed_at }, formatWhen(item.reviewed_at))),
      reviewText(item.review, { clamp: true })));
}

function yearSection(profile, isMe, ctx, initialYear) {
  const el = h("section", { class: "retro", "aria-labelledby": "retro-title" });
  const body = h("div", { class: "retro-body", "aria-live": "polite" });
  let year = initialYear;

  const tabs = h("nav", { class: "list-tabs", "aria-label": "Escolher o ano" });
  function renderTabs() {
    tabs.replaceChildren(...profile.years.map((y) => h("button", {
      class: "btn small ghost", type: "button", "aria-current": y === year ? "true" : "false",
      onclick: () => {
        if (y === year) return;
        year = y;
        replaceUrl(`${location.pathname}?ano=${y}`);
        renderTabs();
        load();
      },
    }, String(y))));
  }

  async function load() {
    body.setAttribute("aria-busy", "true");
    let data;
    try {
      data = await api(`/users/${encodeURIComponent(profile.user.username)}/years/${year}`);
    } catch (err) {
      if (ctx.isCurrent()) body.replaceChildren(loadError(err.message));
      return;
    }
    if (!ctx.isCurrent() || data.year !== year) return;
    body.removeAttribute("aria-busy");
    const who = isMe ? "você" : profile.user.username;
    const best = shelf({ title: "Melhores notas do ano" });
    best.fill(data.best.map((item) => noteCard(item, score(item.rating))));
    body.replaceChildren(
      h("p", { class: "retro-headline" }, `Em ${year}, `, h("strong", {}, summary(who, data.by_kind)), "."),
      h("div", { class: "stats-row" },
        stat(data.total, data.total === 1 ? "obra concluída" : "obras concluídas"),
        ...(data.pages_read ? [stat(data.pages_read.toLocaleString("pt-BR"), "páginas lidas")] : []),
        stat(data.average_rating != null ? `★ ${data.average_rating.toFixed(1)}` : "—", "nota média no ano"),
        stat(data.reviews, data.reviews === 1 ? "resenha" : "resenhas")),
      h("div", { class: "retro-grid" },
        h("div", { class: "panel" },
          h("h3", {}, "Mês a mês"),
          monthChart(data.months),
          h("div", { class: "legend" },
            h("span", { class: "dot-legend movie" }, `${KIND.movie.icon} Filmes`),
            h("span", { class: "dot-legend book" }, `${KIND.book.icon} Livros`))),
        h("div", { class: "panel" },
          h("h3", {}, "Gêneros favoritos"),
          data.top_genres.length ? genreBars(data.top_genres) : h("p", { class: "muted" }, "Sem gêneros informados."))),
      ...(data.best.length ? [best.el] : []),
      h("h3", { class: "retro-all" }, `Tudo o que ${isMe ? "você concluiu" : `${profile.user.username} concluiu`} em ${year}`),
      h("div", { class: "grid" }, data.works.map((item) => noteCard(item, `✓ ${formatWhen(item.completed_at)}`))));
  }

  if (!profile.years.length) {
    el.append(h("h2", { id: "retro-title" }, "Retrospectiva"),
      h("p", { class: "muted" }, isMe
        ? "Marque filmes e livros como concluídos para montar a sua retrospectiva do ano."
        : "Ainda não há filmes ou livros concluídos."));
    return { el, load: () => {} };
  }
  renderTabs();
  el.append(h("div", { class: "retro-head" }, h("h2", { id: "retro-title" }, "Retrospectiva"), tabs), body);
  body.replaceChildren(h("div", { class: "skeleton block" }));
  return { el, load };
}

export async function renderProfile(ctx) {
  const username = decodeURIComponent(ctx.params.username);
  const app = $("#app");
  if (!ctx.soft) app.replaceChildren(skeleton());

  let profile;
  try {
    profile = await api(`/users/${encodeURIComponent(username)}`);
  } catch (err) {
    if (!ctx.isCurrent()) return;
    setTitle(err.status === 404 ? "Usuário não encontrado" : "Erro");
    app.replaceChildren(err.status === 404 ? notFound() : loadError(err.message));
    return;
  }
  if (!ctx.isCurrent()) return;

  const name = profile.user.username;
  const isMe = state.user?.username.toLowerCase() === name.toLowerCase();
  setTitle(`Perfil de ${name}`);
  const asked = Number.parseInt(ctx.query.get("ano"), 10);
  const year = profile.years.includes(asked) ? asked : profile.years[0];
  replaceUrl(`${profileUrl(name)}${year && year !== profile.years[0] ? `?ano=${year}` : ""}`);

  const { stats } = profile;
  const since = new Date(`${profile.user.member_since}T12:00:00`);
  const head = h("header", { class: "profile-head" },
    h("span", { class: "avatar big", "aria-hidden": "true" }, name[0].toUpperCase()),
    h("div", {},
      h("h1", {}, name),
      h("p", { class: "muted" },
        `No BookMovie desde ${MONTHS[since.getMonth()]}. de ${since.getFullYear()}`,
        isMe ? " · este é o seu perfil público" : "")),
    isMe ? h("a", { class: "btn small ghost", href: "/minha-lista" }, "Minha lista") : null);

  const retro = yearSection(profile, isMe, ctx, year);
  const favorites = shelf({ title: "Favoritos" });
  favorites.fill(profile.favorites.map((item) => noteCard(item, score(item.rating))));
  const recent = shelf({ title: "Concluídos recentemente" });
  recent.fill(profile.recent.map((item) => noteCard(item, `✓ ${formatWhen(item.completed_at)}`)));
  const empty = !profile.favorites.length && !profile.recent.length && !profile.reviews.length;

  app.replaceChildren(h("div", { class: "profile" },
    head,
    h("div", { class: "stats-row" },
      stat(stats.by_kind.movie.done, KIND.movie.doneStat),
      stat(stats.by_kind.book.done, KIND.book.doneStat),
      stat(stats.by_status.want, "na lista"),
      stat(stats.rated, "avaliados"),
      stat(stats.reviews, stats.reviews === 1 ? "resenha" : "resenhas"),
      stat(stats.average_rating != null ? `★ ${stats.average_rating.toFixed(1)}` : "—", "nota média")),
    retro.el,
    ...(profile.favorites.length ? [favorites.el] : []),
    ...(profile.recent.length ? [recent.el] : []),
    ...(profile.reviews.length
      ? [h("section", {}, h("h2", {}, "Últimas resenhas"), h("div", { class: "reviews" }, profile.reviews.map(reviewItem)))]
      : []),
    ...(empty && isMe
      ? [h("div", { class: "empty" }, "Dê notas, escreva resenhas e marque o que já viu ou leu: tudo aparece aqui.")]
      : [])));
  retro.load();
}
