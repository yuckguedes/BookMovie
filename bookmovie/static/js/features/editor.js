/** Janela de adicionar ao catálogo (busca no TMDB / Open Library ou cadastro manual) e de editar. */

import { api, query } from "../core/api.js";
import { $, $$, h } from "../core/dom.js";
import { emit } from "../core/events.js";
import { KIND } from "../core/labels.js";
import { navigate } from "../core/router.js";
import { state } from "../core/state.js";
import { cover, workUrl } from "../components/cards.js";
import { toast } from "../components/toast.js";
import { openAuth } from "./auth.js";

const external = (href, text) => h("a", { href, target: "_blank", rel: "noopener" }, text);

const SEARCH_SOURCES = {
  tmdb: {
    path: "/search/movies",
    name: "TMDB",
    placeholder: "Título do filme…",
    hint: () => ["Os dados, pôsteres e sinopses vêm do ", external("https://www.themoviedb.org", "TMDB"), ", em português."],
    empty: "Nenhum filme encontrado. Tente o título original ou em português.",
  },
  openlibrary: {
    path: "/search/books",
    name: "Open Library",
    placeholder: "Título, autor ou ISBN…",
    hint: () => ["Os dados e capas vêm do ", external("https://openlibrary.org", "Open Library"), ". A busca pode levar alguns segundos."],
    empty: "Nenhum livro encontrado. Tente outro título ou o nome do autor.",
  },
};

let searchSource = "openlibrary";
let editingId = null;
let searchSeq = 0;

const dialog = () => $("#edit-dialog");

function showFormError(message) {
  const el = $("#edit-error");
  el.textContent = message || "";
  el.hidden = !message;
}

/** Mostra a aba de busca (de filmes ou de livros) ou o formulário manual. */
function showPane(pane, source) {
  if (pane === "search") searchSource = source || searchSource;
  for (const tab of $$("#add-tabs .tab")) {
    const active = tab.dataset.pane === pane && (pane !== "search" || tab.dataset.source === searchSource);
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", active ? "true" : "false");
  }
  $("#pane-search").hidden = pane !== "search";
  $("#edit-form").hidden = pane !== "manual";
  if (pane === "search") {
    const src = SEARCH_SOURCES[searchSource];
    $("#source-query").placeholder = src.placeholder;
    $("#search-hint").replaceChildren(...src.hint());
    $("#source-results").replaceChildren();
    $("#source-query").focus();
  } else {
    $("#e-title").focus();
  }
}

function setFormKind(kind) {
  $("#e-kind").value = kind;
  $("#edit-form").classList.toggle("kind-book", kind === "book");
  $("#edit-form").classList.toggle("kind-movie", kind === "movie");
  $("#e-creator-label").textContent = KIND[kind].creator;
}

function fillForm(work) {
  setFormKind(work?.kind ?? (state.kind || "movie"));
  $("#e-title").value = work?.title ?? "";
  $("#e-creator").value = work?.creator ?? "";
  $("#e-year").value = work?.year ?? "";
  $("#e-genre").value = work?.genre ?? "";
  $("#e-cover").value = work?.cover_url ?? "";
  $("#e-pages").value = work?.pages ?? "";
  $("#e-synopsis").value = work?.synopsis ?? "";
  $("#e-theaters").checked = work?.in_theaters ?? false;
  showFormError("");
}

/** Sugestões de gênero no formulário (os que já existem no catálogo). */
async function loadGenreOptions() {
  try {
    const stats = await api("/works/stats");
    const genres = Object.keys(stats.by_genre).sort((a, b) => a.localeCompare(b, "pt-BR"));
    $("#genre-options").replaceChildren(...genres.map((g) => h("option", { value: g })));
  } catch {
    /* sem sugestões; o campo continua livre */
  }
}

/** Abre a janela de adicionar. Sem argumentos, escolhe a busca pelo tipo selecionado no topo. */
export function openAdd(pane = "search", source) {
  if (!state.user) {
    openAuth("login", "Entre na sua conta para adicionar ao catálogo.");
    return;
  }
  const tmdbOn = state.config.tmdb_enabled;
  $("#add-tabs [data-source=tmdb]").hidden = !tmdbOn;
  if (!source) source = state.kind === "book" || !tmdbOn ? "openlibrary" : "tmdb";
  if (source === "tmdb" && !tmdbOn) pane = "manual";
  editingId = null;
  $("#edit-title").textContent = "Adicionar ao catálogo";
  $("#add-tabs").hidden = false;
  fillForm(null);
  loadGenreOptions();
  dialog().showModal();
  showPane(pane, source);
}

export function openEditor(work) {
  if (!state.user) {
    openAuth("login");
    return;
  }
  editingId = work.id;
  $("#edit-title").textContent = `Editar ${KIND[work.kind].one.toLowerCase()}`;
  $("#add-tabs").hidden = true;
  fillForm(work);
  loadGenreOptions();
  dialog().showModal();
  showPane("manual");
}

async function submitForm(ev) {
  ev.preventDefault();
  const number = (sel) => ($(sel).value === "" ? null : Number($(sel).value));
  const kind = $("#e-kind").value;
  const body = {
    kind,
    title: $("#e-title").value,
    creator: $("#e-creator").value,
    year: number("#e-year"),
    genre: $("#e-genre").value,
    cover_url: $("#e-cover").value,
    synopsis: $("#e-synopsis").value,
    pages: kind === "book" ? number("#e-pages") : null,
    in_theaters: kind === "movie" && $("#e-theaters").checked,
  };
  const id = editingId;
  try {
    const work = await api(id ? `/works/${id}` : "/works", { method: id ? "PUT" : "POST", body });
    dialog().close();
    if (id) {
      toast("Alterações salvas.");
      emit("catalog", work);
    } else {
      toast(`“${work.title}” adicionado ao catálogo.`);
      navigate(workUrl(work));
    }
  } catch (err) {
    showFormError(err.message);
  }
}

async function searchExternal(ev) {
  ev.preventDefault();
  const source = searchSource;
  const src = SEARCH_SOURCES[source];
  const q = $("#source-query").value.trim();
  const box = $("#source-results");
  const seq = ++searchSeq;
  box.replaceChildren(h("div", { class: "empty" }, `Buscando no ${src.name}…`));
  try {
    const { results } = await api(`${src.path}${query({ q })}`);
    if (seq !== searchSeq || searchSource !== source) return; // nova busca ou troca de aba no meio
    box.replaceChildren(...(results.length ? results.map(resultItem) : [h("div", { class: "empty" }, src.empty)]));
  } catch (err) {
    if (seq === searchSeq) box.replaceChildren(h("div", { class: "empty" }, err.message));
  }
}

function openButton(id) {
  return h("a", { class: "btn small ghost", href: `/obra/${id}`, onclick: () => dialog().close() }, "Abrir");
}

function resultItem(item) {
  const action = item.in_catalog_id
    ? openButton(item.in_catalog_id)
    : h("button", { class: "btn small primary", type: "button", onclick: (ev) => importItem(item, ev.currentTarget) }, "+ Adicionar");
  const original = item.original_title && item.original_title !== item.title ? item.original_title : null;
  return h("div", { class: "source-item" },
    cover({ ...item, avg_rating: null }, { badges: false }),
    h("div", { class: "info" },
      h("strong", {}, item.title),
      h("span", {}, [item.creator, item.year, item.genre, original].filter(Boolean).join(" · "))),
    action);
}

async function importItem(item, button) {
  button.disabled = true;
  button.textContent = "Adicionando…";
  try {
    const work = await api("/works/import", { method: "POST", body: { source: item.source, external_id: item.external_id } });
    item.in_catalog_id = work.id;
    button.replaceWith(openButton(work.id));
    toast(`“${work.title}” adicionado ao catálogo.`);
    emit("catalog", work);
  } catch (err) {
    button.disabled = false;
    button.textContent = "+ Adicionar";
    if (err.status !== 401) toast(err.message, { error: true });
  }
}

/** Lista de livros vazia: convida a buscar livros no Open Library. */
export function booksEmptyState() {
  return h("div", { class: "empty" },
    "Nenhum livro aqui ainda.",
    h("button", { class: "btn small primary", type: "button", onclick: () => openAdd("search", "openlibrary") }, "📖 Buscar livros"));
}

export function initEditor() {
  for (const tab of $$("#add-tabs .tab")) {
    tab.addEventListener("click", () => showPane(tab.dataset.pane, tab.dataset.source));
  }
  $("#e-kind").addEventListener("change", (ev) => setFormKind(ev.target.value));
  $("#edit-form").addEventListener("submit", submitForm);
  $("#source-search-form").addEventListener("submit", searchExternal);
}
