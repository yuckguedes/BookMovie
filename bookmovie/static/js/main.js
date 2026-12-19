/** Ponto de entrada: registra as páginas, liga o topo e as janelas e desenha a página atual. */

import { $, $$ } from "./core/dom.js";
import { on } from "./core/events.js";
import { KIND, SHOWS } from "./core/labels.js";
import { navigate, render, replaceUrl, route, startRouter } from "./core/router.js";
import { setKind, state } from "./core/state.js";
import { initAuth } from "./features/auth.js";
import { initDialogs } from "./features/dialogs.js";
import { initEditor } from "./features/editor.js";
import { renderCatalog } from "./views/catalog.js";
import { renderHome } from "./views/home.js";
import { renderList } from "./views/list.js";
import { renderProfile } from "./views/profile.js";
import { renderWork } from "./views/work.js";

route("home", /^\/$/, renderHome);
route("catalog", /^\/catalogo\/?$/, renderCatalog);
route("list", /^\/minha-lista\/?$/, renderList);
route("work", /^\/obra\/(?<id>\d+)\/?$/, renderWork);
route("profile", /^\/perfil\/(?<username>[^/]+)\/?$/, renderProfile);

let currentRoute = null;

function updateNav(name) {
  for (const link of $$(".nav a")) {
    const active = link.dataset.nav === name;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

function updateKindSwitch() {
  for (const button of $$(".kind-switch button")) {
    button.setAttribute("aria-checked", button.dataset.kind === state.kind ? "true" : "false");
  }
}

/** O endereço atual com o novo tipo (catálogo e minha lista guardam o tipo na URL). */
function urlWithKind(kind) {
  const url = new URL(location.href);
  const params = url.searchParams;
  if (kind) params.set("tipo", KIND[kind].slug);
  else params.delete("tipo");
  params.delete("pagina");
  params.delete("genero");
  const show = SHOWS[params.get("mostrar")];
  if (show && !show.kinds.includes(kind)) {
    params.delete("mostrar");
    params.delete("ordem");
  }
  return url;
}

function bindTopbar() {
  for (const button of $$(".kind-switch button")) {
    button.addEventListener("click", () => setKind(button.dataset.kind));
  }
  $("#search-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const params = new URLSearchParams();
    if (state.kind) params.set("tipo", KIND[state.kind].slug);
    const q = $("#search").value.trim();
    if (q) params.set("busca", q);
    const text = params.toString();
    navigate(`/catalogo${text ? `?${text}` : ""}`);
  });
}

on("route", (ctx) => {
  currentRoute = ctx.name;
  updateNav(ctx.name);
  if (ctx.name !== "catalog") $("#search").value = "";
});
on("kind", ({ rerender }) => {
  updateKindSwitch();
  if (!rerender) return;
  if (currentRoute === "catalog" || currentRoute === "list") navigate(urlWithKind(state.kind), { replace: true, keepScroll: true });
  else render({ soft: true });
});
on("auth", () => render({ soft: true }));
on("catalog", () => render({ soft: true }));
on("entry", () => {
  // A página da obra já se atualiza sozinha; as outras redesenham as listas
  if (currentRoute !== "work" && currentRoute !== "profile") render({ soft: true });
});

// Endereços antigos (#/catalogo, #/minha-lista) continuam funcionando
const legacy = location.hash.match(/^#\/(catalogo|minha-lista)/);
if (legacy) replaceUrl(`/${legacy[1]}`);

initDialogs();
initAuth();
initEditor();
bindTopbar();
updateKindSwitch();
startRouter();
render();
