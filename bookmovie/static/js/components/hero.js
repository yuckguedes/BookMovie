/** Destaque rotativo do início: troca sozinho a cada 7 s; pausa com o mouse ou o foco em cima. */

import { h } from "../core/dom.js";
import { coverGradient, cssUrl, formatDate } from "../core/format.js";
import { KIND, STATUS_ICON } from "../core/labels.js";
import { setEntry } from "../features/entries.js";
import { workUrl } from "./cards.js";

const INTERVAL = 7000;
let timer = null;
// Lembra o slide visível: ao redesenhar o início (ex.: depois de "Quero ver"), continua nele.
let memory = { key: "", index: 0 };

export function stopHero() {
  clearInterval(timer);
  timer = null;
}

function kicker(work) {
  if (work.in_theaters) return "Em cartaz nos cinemas";
  if (work.coming_soon) return `Estreia ${formatDate(work.release_date, true)}`;
  if (work.trending_rank) return `#${work.trending_rank} em alta esta semana`;
  return work.kind === "book" ? "Livro em destaque" : "Lançamento";
}

function statusAction(work) {
  const k = KIND[work.kind];
  if (work.my_status) {
    return h("a", { class: "btn ghost", href: workUrl(work) }, `${STATUS_ICON[work.my_status]} ${k.status[work.my_status]}`);
  }
  const button = h("button", { class: "btn ghost", type: "button" }, `+ ${k.status.want}`);
  button.addEventListener("click", async () => {
    button.disabled = true;
    const updated = await setEntry(work, { status: "want" });
    if (updated) button.replaceWith(statusAction(updated));
    else button.disabled = false;
  });
  return button;
}

function slide(work) {
  const k = KIND[work.kind];
  const bg = h("div", { class: "hero-bg" });
  const image = work.backdrop_url || work.cover_url;
  bg.style.backgroundImage = image ? `${cssUrl(image)}, ${coverGradient(work.title)}` : coverGradient(work.title);
  return h("div", { class: "hero-slide", role: "group", "aria-roledescription": "slide", "aria-label": work.title },
    bg,
    h("div", { class: "hero-content" },
      h("span", { class: "kicker" }, kicker(work)),
      h("h2", {}, work.title),
      h("div", { class: "meta" },
        [work.year, work.genre, `${k.creator}: ${work.creator}`].filter(Boolean).join(" · "),
        work.avg_rating != null ? `  ·  ★ ${work.avg_rating.toFixed(1)}` : ""),
      work.synopsis ? h("p", { class: "clamp" }, work.synopsis) : null,
      h("div", { class: "actions" },
        h("a", { class: "btn primary", href: workUrl(work) }, "Ver detalhes"),
        statusAction(work))));
}

/** Desenha o destaque em `container`. Sem obras, mostra `empty` (elemento de boas-vindas). */
export function renderHero(container, items, empty) {
  stopHero();
  container.classList.remove("loading");
  if (!items.length) {
    container.replaceChildren(empty);
    return;
  }
  const key = items.map((w) => w.id).join(",");
  let index = key === memory.key ? Math.min(memory.index, items.length - 1) : 0;
  memory = { key, index };

  const slides = items.map(slide);
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const dots = items.map((work, i) =>
    h("button", { class: "dot", type: "button", "aria-label": `Mostrar ${work.title}`, onclick: () => { show(i); restart(); } }));
  function show(i) {
    index = (i + slides.length) % slides.length;
    memory.index = index;
    slides.forEach((s, n) => {
      s.classList.toggle("active", n === index);
      s.inert = n !== index; // só o slide visível recebe foco e cliques
    });
    dots.forEach((d, n) => d.setAttribute("aria-current", n === index ? "true" : "false"));
  }
  function restart() {
    stopHero();
    if (slides.length > 1 && !reducedMotion) timer = setInterval(() => show(index + 1), INTERVAL);
  }

  const controls = slides.length > 1
    ? h("div", { class: "hero-controls" },
        h("button", { class: "hero-arrow", type: "button", "aria-label": "Anterior", onclick: () => { show(index - 1); restart(); } }, "‹"),
        h("div", { class: "dots" }, dots),
        h("button", { class: "hero-arrow", type: "button", "aria-label": "Próximo", onclick: () => { show(index + 1); restart(); } }, "›"))
    : null;

  container.replaceChildren(...slides, ...(controls ? [controls] : []));
  container.onmouseenter = stopHero;
  container.onmouseleave = restart;
  container.onfocusin = stopHero;
  container.onfocusout = (ev) => {
    if (!container.contains(ev.relatedTarget)) restart();
  };
  show(index);
  restart();
}
