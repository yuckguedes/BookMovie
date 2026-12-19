/** Resenhas: a minha (escrever, editar, apagar) e a lista das resenhas de todos numa obra. */

import { api, query } from "../core/api.js";
import { h } from "../core/dom.js";
import { formatDate, plural } from "../core/format.js";
import { KIND } from "../core/labels.js";
import { state } from "../core/state.js";
import { loadError } from "../components/cards.js";
import { setEntry } from "./entries.js";

const MAX = 5000;
const PER_PAGE = 5;

export const profileUrl = (username) => `/perfil/${encodeURIComponent(username)}`;

/** "2026-12-19T15:30:00-03:00" -> "19 dez" */
export const formatWhen = (iso) => (iso ? formatDate(iso.slice(0, 10)) : "");

/** Um parágrafo por linha em branco; o texto entra como texto (nunca HTML). */
export function reviewText(text, { clamp = false } = {}) {
  return h("div", { class: `review-text${clamp ? " clamp" : ""}` },
    text.split(/\n{2,}/).map((part) => h("p", {}, part)));
}

/**
 * Bloco "Minha resenha" da página da obra. `apply(promise)` é a função da página que
 * aplica a resposta da API (atualiza a obra e redesenha os blocos pessoais).
 */
export function myReview(work, apply) {
  const box = h("div", { class: "my-review" });

  function view() {
    if (!work.my_review) {
      box.replaceChildren(h("button", { class: "btn small ghost", type: "button", "data-key": "review-write", onclick: edit },
        "✍ Escrever resenha"));
      return;
    }
    box.replaceChildren(
      reviewText(work.my_review),
      h("div", { class: "review-actions" },
        h("button", { class: "btn small ghost", type: "button", "data-key": "review-edit", onclick: edit }, "Editar resenha"),
        h("button", { class: "btn small ghost", type: "button", "data-key": "review-delete",
          onclick: () => apply(setEntry(work, { review: null })) }, "Apagar resenha")));
  }

  function edit() {
    const textarea = h("textarea", {
      rows: "6", maxlength: String(MAX), "aria-label": "Sua resenha",
      placeholder: `O que você achou d${work.kind === "book" ? "este livro" : "este filme"}? Sem spoilers, se puder.`,
    });
    textarea.value = work.my_review || "";
    const counter = h("span", { class: "muted counter", "aria-live": "polite" });
    const save = h("button", { class: "btn small primary", type: "submit" }, "Salvar resenha");
    const update = () => {
      counter.textContent = `${textarea.value.length}/${MAX}`;
      save.disabled = !textarea.value.trim();
    };
    textarea.addEventListener("input", update);
    const form = h("form", { class: "review-form" }, textarea,
      h("div", { class: "review-actions" }, save,
        h("button", { class: "btn small ghost", type: "button", onclick: view }, "Cancelar"), counter));
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      save.disabled = true;
      await apply(setEntry(work, { review: textarea.value }));
      update(); // se deu erro, o formulário continua aberto com o texto
    });
    textarea.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        ev.preventDefault();
        view();
      }
    });
    box.replaceChildren(form);
    update();
    textarea.focus();
  }

  view();
  return box;
}

/** Seção "Resenhas" com as resenhas de todos, das mais novas para as mais antigas. */
export function reviewsSection(work, ctx) {
  const title = h("h2", {}, "Resenhas");
  const list = h("div", { class: "reviews" }, h("div", { class: "skeleton block" }));
  const more = h("button", { class: "btn small ghost", type: "button", hidden: true }, "Ver mais resenhas");
  const el = h("section", { class: "reviews-section", "aria-live": "polite" }, title, list, more);
  let page = 1;

  function item(review) {
    const k = KIND[work.kind];
    const mine = review.username === state.user?.username;
    return h("article", { class: "review" },
      h("header", {},
        h("a", { class: "review-author", href: profileUrl(review.username) },
          h("span", { class: "avatar small", "aria-hidden": "true" }, review.username[0].toUpperCase()),
          review.username, mine ? h("span", { class: "muted" }, " (você)") : null),
        review.rating != null ? h("span", { class: "review-score" }, `★ ${review.rating}`) : null,
        review.status ? h("span", { class: "muted" }, k.status[review.status]) : null,
        h("time", { class: "muted", datetime: review.reviewed_at }, formatWhen(review.reviewed_at))),
      reviewText(review.review));
  }

  async function load({ append = false } = {}) {
    more.disabled = true;
    let data;
    try {
      data = await api(`/works/${work.id}/reviews${query({ page, per_page: PER_PAGE })}`);
    } catch (err) {
      if (ctx.isCurrent()) list.replaceChildren(loadError(err.message));
      return;
    }
    if (!ctx.isCurrent()) return;
    title.textContent = data.total ? `Resenhas (${data.total})` : "Resenhas";
    const items = data.items.map(item);
    if (append) list.append(...items);
    else list.replaceChildren(...(items.length ? items : [h("p", { class: "muted" },
      `Ninguém escreveu uma resenha ainda. ${state.user ? "Seja a primeira pessoa!" : "Entre para escrever a primeira."}`)]));
    more.hidden = page * PER_PAGE >= data.total;
    more.disabled = false;
    more.textContent = `Ver mais resenhas (${plural(data.total - page * PER_PAGE, "restante", "restantes")})`;
  }

  more.addEventListener("click", () => {
    page += 1;
    load({ append: true });
  });

  return {
    el,
    load,
    /** Recarrega do começo (ex.: depois de salvar a minha). */
    reload() {
      page = 1;
      return load();
    },
  };
}
