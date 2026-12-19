/**
 * Página da obra (/obra/<id>): capa, dados, nota da comunidade, minha lista, minha nota e minha resenha,
 * sinopse, trailer, elenco, resenhas de todos e "Mais de <gênero>".
 */

import { api, query } from "../core/api.js";
import { $, h, setTitle } from "../core/dom.js";
import { coverGradient, cssUrl, formatDate, formatRuntime, plural } from "../core/format.js";
import { KIND, SOURCES, STATUSES, STATUS_ICON } from "../core/labels.js";
import { canGoBack, navigate } from "../core/router.js";
import { state, takeBootWork } from "../core/state.js";
import { card, cover, shelf } from "../components/cards.js";
import { starRating } from "../components/stars.js";
import { toast } from "../components/toast.js";
import { openAuth } from "../features/auth.js";
import { confirmDialog } from "../features/dialogs.js";
import { openEditor } from "../features/editor.js";
import { removeEntry, setEntry } from "../features/entries.js";
import { myReview, reviewsSection } from "../features/reviews.js";

const extrasCache = new Map(); // id da obra -> duração, elenco e trailer (já buscados nesta visita)

export async function renderWork(ctx) {
  const id = Number(ctx.params.id);
  const app = $("#app");
  let work = takeBootWork(id);
  if (!work) {
    if (!ctx.soft) app.replaceChildren(skeleton());
    try {
      work = await api(`/works/${id}`);
    } catch (err) {
      if (!ctx.isCurrent()) return;
      setTitle(err.status === 404 ? "Obra não encontrada" : "Erro");
      app.replaceChildren(err.status === 404 ? notFound() : errorBox(err.message));
      return;
    }
    if (!ctx.isCurrent()) return;
  }
  const page = workPage(work, ctx);
  app.replaceChildren(page.el);
  page.loadExtras();
  page.loadSimilar();
  page.reviews.load();
}

function skeleton() {
  return h("div", { class: "work-page", "aria-busy": "true" },
    h("div", { class: "work-banner skeleton" }),
    h("div", { class: "work-head" },
      h("div", { class: "skeleton poster" }),
      h("div", { class: "work-info" },
        h("div", { class: "skeleton title" }),
        h("div", { class: "skeleton line" }),
        h("div", { class: "skeleton line short" }))),
    h("div", { class: "work-body" }, h("div", { class: "skeleton block" })));
}

function notFound() {
  return h("section", { class: "not-found" },
    h("h1", {}, "Obra não encontrada"),
    h("p", {}, "Ela pode ter sido removida do catálogo."),
    h("a", { class: "btn primary", href: "/catalogo" }, "Ver o catálogo"));
}

function errorBox(message) {
  return h("section", { class: "not-found" },
    h("h1", {}, "Não foi possível abrir"),
    h("p", {}, message),
    h("a", { class: "btn primary", href: location.pathname }, "Tentar de novo"));
}

function banner(work) {
  const image = h("div", { class: "work-banner-img" });
  const url = work.backdrop_url || work.cover_url;
  image.style.backgroundImage = url ? `${cssUrl(url)}, ${coverGradient(work.title)}` : coverGradient(work.title);
  // Só a capa (vertical): vira um fundo desfocado
  return h("div", { class: `work-banner${work.backdrop_url ? "" : " blur"}`, "aria-hidden": "true" }, image);
}

function trailerBlock(trailer, title) {
  const box = h("div", { class: "trailer" });
  const play = h("button", { class: "trailer-play", type: "button", "aria-label": `Assistir ao trailer de ${title}` },
    h("img", { src: `https://i.ytimg.com/vi/${encodeURIComponent(trailer.key)}/hqdefault.jpg`, alt: "", loading: "lazy" }),
    h("span", { class: "play-icon", "aria-hidden": "true" }, "▶"),
    h("span", { class: "trailer-label" }, trailer.language === "pt" ? "Trailer" : "Trailer (original)"));
  play.addEventListener("click", () => {
    // O vídeo só carrega quando a pessoa pede (sem cookies do YouTube até lá)
    box.replaceChildren(h("iframe", {
      src: `https://www.youtube-nocookie.com/embed/${encodeURIComponent(trailer.key)}?autoplay=1&rel=0`,
      title: `Trailer de ${title}`,
      allow: "autoplay; encrypted-media; picture-in-picture; fullscreen",
      allowfullscreen: true,
      referrerpolicy: "strict-origin-when-cross-origin",
    }));
  });
  box.append(play);
  return box;
}

function castList(cast) {
  return h("div", { class: "cast" }, cast.map((person) =>
    h("div", { class: "person" },
      person.photo_url
        ? h("img", { src: person.photo_url, alt: "", loading: "lazy", referrerpolicy: "no-referrer" })
        : h("span", { class: "no-photo", "aria-hidden": "true" }, person.name.charAt(0)),
      h("strong", {}, person.name),
      person.character ? h("span", {}, person.character) : null)));
}

function similarHref(work) {
  const p = new URLSearchParams({ tipo: KIND[work.kind].slug });
  if (work.genre) p.set("genero", work.genre);
  p.set("ordem", "melhor-avaliados");
  return `/catalogo?${p}`;
}

function workPage(initial, ctx) {
  let work = initial;
  let extras = extrasCache.get(work.id) || {};
  const k = KIND[work.kind];
  setTitle(`${work.title}${work.year ? ` (${work.year})` : ""}`);

  const meta = h("div", { class: "meta" });
  const community = h("div", { class: "community" });
  const personal = h("section", { class: "personal", "aria-label": "Minha lista e minha nota" });
  const synopsis = h("section", {});
  const trailer = h("section", { hidden: true }, h("h2", {}, "Trailer"));
  const cast = h("section", { hidden: true }, h("h2", {}, "Elenco"));
  const reviews = reviewsSection(work, ctx);
  const similar = shelf({
    title: work.genre ? `Mais de ${work.genre}` : `Mais ${k.many.toLowerCase()}`,
    href: similarHref(work),
  });

  function renderMeta() {
    meta.textContent = [
      work.year, work.genre, formatRuntime(extras.runtime), `${k.creator}: ${work.creator}`,
      work.pages ? `${work.pages} páginas` : null,
    ].filter(Boolean).join(" · ");
  }

  function renderCommunity() {
    community.replaceChildren(...(work.avg_rating != null
      ? [h("strong", {}, `★ ${work.avg_rating.toFixed(1)}`), `média de ${plural(work.ratings_count, "nota", "notas")}`]
      : ["Ainda sem notas da comunidade."]));
  }

  function renderSynopsis(loading = false) {
    synopsis.replaceChildren(h("h2", {}, "Sinopse"),
      work.synopsis
        ? h("p", { class: "synopsis" }, work.synopsis)
        : h("p", { class: "muted" }, loading ? "Carregando sinopse…" : "Sem sinopse disponível."));
  }

  /** Aplica a resposta de setEntry/removeEntry e mantém o foco no mesmo controle. */
  async function apply(promise) {
    const focusKey = document.activeElement?.closest?.("[data-key]")?.dataset.key;
    const updated = await promise;
    if (!updated || !ctx.isCurrent()) return;
    const reviewChanged = updated.my_review !== work.my_review;
    work = { ...work, ...updated };
    renderCommunity();
    renderPersonal();
    if (reviewChanged) reviews.reload();
    if (focusKey) personal.querySelector(`[data-key="${focusKey}"]`)?.focus();
  }

  function renderPersonal() {
    if (!state.user) {
      personal.replaceChildren(h("div", { class: "login-cta" },
        h("span", {}, "Entre para dar sua nota e adicionar à sua lista."),
        h("button", { class: "btn primary small", type: "button", onclick: () => openAuth("login") }, "Entrar")));
      return;
    }
    const buttons = STATUSES.map((value) => h("button", {
      class: "btn small toggle", type: "button", "data-key": `status-${value}`,
      "aria-pressed": work.my_status === value ? "true" : "false",
      onclick: () => apply(setEntry(work, { status: value })),
    }, `${STATUS_ICON[value]} ${k.status[value]}`));
    if (work.my_status) {
      buttons.push(h("button", { class: "btn small ghost", type: "button", "data-key": "remove", onclick: removeFromList }, "Remover da lista"));
    }
    const [stars, value] = starRating(work.my_rating, (rating) => apply(setEntry(work, { rating })));
    stars.dataset.key = "stars";
    personal.replaceChildren(
      h("div", {}, h("div", { class: "section-label" }, "Minha lista"), h("div", { class: "status-buttons" }, buttons)),
      h("div", {}, h("div", { class: "section-label" }, "Minha nota"),
        h("div", { class: "rating-row" }, stars, value,
          work.my_rating != null
            ? h("button", { class: "btn small ghost", type: "button", "data-key": "clear", onclick: () => apply(setEntry(work, { rating: null })) }, "Limpar nota")
            : null)),
      h("div", { class: "personal-review" }, h("div", { class: "section-label" }, "Minha resenha"), myReview(work, apply)));
  }

  async function removeFromList() {
    if (work.my_review) {
      const ok = await confirmDialog({
        title: "Remover da sua lista?",
        message: "Sua resenha desta obra também será apagada.",
        confirmLabel: "Remover",
      });
      if (!ok) return;
    }
    apply(removeEntry(work));
  }

  function renderExtras() {
    renderMeta();
    if (extras.trailer) {
      trailer.replaceChildren(h("h2", {}, "Trailer"), trailerBlock(extras.trailer, work.title));
      trailer.hidden = false;
    }
    if (extras.cast?.length) {
      cast.replaceChildren(h("h2", {}, "Elenco"), castList(extras.cast));
      cast.hidden = false;
    }
  }

  /** Busca na fonte o que não fica guardado (elenco, trailer, duração) ou completa um livro sem sinopse. */
  async function loadExtras() {
    const tmdb = work.source === "tmdb" && state.config.tmdb_enabled;
    const incompleteBook = work.source === "openlibrary" && (!work.synopsis || !work.genre);
    if (!tmdb && !incompleteBook) return;
    if (extrasCache.has(work.id)) {
      renderExtras();
      return;
    }
    if (tmdb) {
      trailer.replaceChildren(h("h2", {}, "Trailer"), h("div", { class: "trailer skeleton" }));
      trailer.hidden = false;
    } else if (!work.synopsis) {
      renderSynopsis(true);
    }
    let result;
    try {
      result = await api(`/works/${work.id}/extras`);
    } catch {
      if (ctx.isCurrent()) {
        trailer.hidden = true;
        renderSynopsis();
      }
      return; // tenta de novo numa próxima visita
    }
    const { work: completed, ...rest } = result;
    extrasCache.set(work.id, rest);
    if (!ctx.isCurrent()) return;
    extras = rest;
    if (completed) work = { ...work, ...completed };
    if (!extras.trailer) trailer.hidden = true;
    renderSynopsis();
    renderExtras();
  }

  async function loadSimilar() {
    try {
      const data = await api(`/works${query({ kind: work.kind, genre: work.genre, sort: "rating", order: "desc", page: 1, per_page: 13 })}`);
      if (!ctx.isCurrent()) return;
      const items = data.items.filter((w) => w.id !== work.id).slice(0, 12);
      if (items.length) similar.fill(items.map(card));
      else similar.el.hidden = true;
    } catch {
      similar.el.hidden = true;
    }
  }

  async function remove() {
    const ok = await confirmDialog({
      title: `Excluir “${work.title}”?`,
      message: "A obra sai do catálogo, junto com as notas e listas de todos os usuários para ela.",
      confirmLabel: "Excluir",
    });
    if (!ok) return;
    try {
      await api(`/works/${work.id}`, { method: "DELETE" });
      toast("Excluído do catálogo.");
      navigate("/catalogo", { replace: true });
    } catch (err) {
      if (err.status !== 401) toast(err.message, { error: true });
    }
  }

  const source = SOURCES[work.source];
  const tags = h("div", { class: "tags" },
    h("span", { class: "kind-tag" }, `${k.icon} ${k.one}`),
    work.in_theaters ? h("span", { class: "chip theaters" }, "🎟 Em cartaz") : null,
    work.coming_soon ? h("span", { class: "chip soon" }, `📅 Estreia ${formatDate(work.release_date, true)}`) : null,
    work.trending_rank ? h("span", { class: "chip hot" }, `🔥 #${work.trending_rank} em alta`) : null);
  const back = h("a", {
    class: "back-link",
    href: "/catalogo",
    onclick: (ev) => {
      if (canGoBack()) {
        ev.preventDefault();
        history.back();
      }
    },
  }, "‹ Voltar");
  const foot = h("footer", { class: "work-foot" },
    h("span", { class: "source" },
      source ? ["Dados: ", h("a", { href: source.url(work.external_id), target: "_blank", rel: "noopener" }, source.name)] : "Cadastrado manualmente"),
    state.user ? h("button", { class: "btn small ghost", type: "button", onclick: () => openEditor(work) }, "Editar") : null,
    state.user ? h("button", { class: "btn small danger", type: "button", onclick: remove }, "Excluir do catálogo") : null);

  renderMeta();
  renderCommunity();
  renderPersonal();
  renderSynopsis();

  const el = h("article", { class: "work-page" },
    banner(work),
    h("div", { class: "work-head" },
      cover(work, { badges: false }),
      h("div", { class: "work-info" }, back, tags, h("h1", {}, work.title), meta, community)),
    h("div", { class: "work-body" }, personal, synopsis, trailer, cast, reviews.el, similar.el, foot));

  return { el, loadExtras, loadSimilar, reviews };
}
