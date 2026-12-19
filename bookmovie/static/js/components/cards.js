/** Capas, cartões, prateleiras e esqueletos de carregamento. */

import { h } from "../core/dom.js";
import { coverGradient, formatDate } from "../core/format.js";
import { KIND, STATUS_ICON, statusLabel } from "../core/labels.js";
import { state } from "../core/state.js";

export const workUrl = (work) => `/obra/${work.id}`;

/** Capa ou pôster; sem imagem (ou se ela falhar), um fundo colorido com o título. */
export function cover(work, { badges = true } = {}) {
  const el = h("span", { class: "poster" }, h("span", { class: "poster-title" }, work.title));
  el.style.backgroundImage = coverGradient(work.title);
  if (work.cover_url) {
    const img = h("img", { src: work.cover_url, alt: "", loading: "lazy", decoding: "async", referrerpolicy: "no-referrer" });
    img.addEventListener("load", () => {
      // O Open Library devolve uma imagem de 1 px quando não tem a capa
      if (img.naturalWidth < 10) img.remove();
      else el.querySelector(".poster-title")?.remove();
    });
    img.addEventListener("error", () => img.remove());
    el.prepend(img);
  }
  if (badges) {
    if (work.in_theaters) el.append(h("span", { class: "badge" }, "Em cartaz"));
    else if (work.coming_soon) el.append(h("span", { class: "badge soon" }, `Estreia ${formatDate(work.release_date)}`));
    else if (work.trending_rank) el.append(h("span", { class: "badge hot" }, `🔥 #${work.trending_rank}`));
    else if (!state.kind) el.append(h("span", { class: "badge kind", "aria-hidden": "true" }, KIND[work.kind].icon));
    if (work.avg_rating != null) el.append(h("span", { class: "score" }, `★ ${work.avg_rating.toFixed(1)}`));
    if (work.my_status) {
      const label = statusLabel(work.kind, work.my_status);
      el.append(h("span", { class: "mine", title: label, "aria-label": label }, STATUS_ICON[work.my_status]));
    }
  }
  return el;
}

/** Cartão da obra. `note` acrescenta uma linha (ex.: a nota de alguém no perfil). */
export function card(work, options) {
  const note = typeof options === "object" ? options?.note : null; // .map(card) passa o índice
  const meta = [work.year, work.genre || KIND[work.kind].one].filter(Boolean).join(" · ");
  return h("a", { class: "card", href: workUrl(work), "aria-label": `${KIND[work.kind].one}: ${work.title}` },
    cover(work),
    h("span", { class: "card-title" }, work.title),
    h("span", { class: "card-meta" }, meta),
    note ? h("span", { class: "card-note" }, note) : null);
}

/** Cartões das obras, ou a mensagem `empty` (texto ou elemento pronto) quando não há nenhuma. */
export function cardsOrEmpty(works, empty) {
  if (works.length) return works.map(card);
  return [empty instanceof Node ? empty : h("div", { class: "empty" }, empty)];
}

/** Mensagem de erro dentro de uma lista ou grade. */
export const loadError = (message) => h("div", { class: "empty" }, message || "Não foi possível carregar agora. Tente de novo.");

export function skeletonCards(count) {
  return Array.from({ length: count }, () =>
    h("div", { class: "skeleton-card", "aria-hidden": "true" },
      h("div", { class: "skeleton poster" }),
      h("div", { class: "skeleton line" }),
      h("div", { class: "skeleton line short" })));
}

/**
 * Prateleira com rolagem lateral (setas no computador). Começa com esqueletos;
 * `fill(nodes)` coloca o conteúdo quando os dados chegam.
 */
export function shelf({ title, href, linkLabel = "Ver todos" }) {
  const row = h("div", { class: "row" }, skeletonCards(7));
  const prev = h("button", { type: "button", "aria-label": `Voltar em ${title}`, disabled: true }, "‹");
  const next = h("button", { type: "button", "aria-label": `Avançar em ${title}`, disabled: true }, "›");
  const updateArrows = () => {
    prev.disabled = row.scrollLeft <= 2;
    next.disabled = row.scrollLeft + row.clientWidth >= row.scrollWidth - 2;
  };
  prev.addEventListener("click", () => row.scrollBy({ left: -row.clientWidth * 0.9 }));
  next.addEventListener("click", () => row.scrollBy({ left: row.clientWidth * 0.9 }));
  row.addEventListener("scroll", updateArrows, { passive: true });

  const el = h("section", { class: "shelf" },
    h("div", { class: "shelf-head" },
      h("h2", {}, title),
      h("div", { class: "shelf-arrows" }, prev, next),
      href ? h("a", { href }, linkLabel) : null),
    row);
  return {
    el,
    fill(nodes) {
      row.replaceChildren(...nodes);
      requestAnimationFrame(updateArrows);
    },
  };
}
