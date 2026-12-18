"use strict";

// ------------------------------------------------------------------ textos por tipo

const KIND = {
  movie: {
    icon: "🎬", one: "Filme", many: "Filmes", creator: "Direção",
    status: { want: "Quero ver", in_progress: "Assistindo", done: "Assistido" },
    doneStat: "filmes vistos",
  },
  book: {
    icon: "📖", one: "Livro", many: "Livros", creator: "Autoria",
    status: { want: "Quero ler", in_progress: "Lendo", done: "Lido" },
    doneStat: "livros lidos",
  },
};
const GENERIC_STATUS = { want: "Na lista", in_progress: "Em andamento", done: "Concluídos" };
const STATUS_ICON = { want: "🔖", in_progress: "▶", done: "✓" };
const PER_PAGE = 24;

const statusLabel = (kind, status) => (kind ? KIND[kind].status[status] : GENERIC_STATUS[status]);

const state = {
  user: null,
  route: "home",
  kind: localStorage.getItem("bookmovie.kind") || "",
  catalog: { page: 1, q: "", genre: "", year: "", inTheaters: false, sort: "id:desc" },
  listTab: "",
  listPage: 1,
  current: null, // obra aberta no diálogo de detalhes
  config: { tmdb_enabled: false, now_playing_synced_at: null },
  searchSource: "openlibrary",
  syncTried: false,
  editingId: null,
  authMode: "login",
};
if (!["", "movie", "book"].includes(state.kind)) state.kind = "";

const $ = (sel, root = document) => root.querySelector(sel);

/** Cria elementos sem usar innerHTML (todo texto vira nó de texto). */
function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value == null || value === false) continue;
    if (key === "class") el.className = value;
    else if (key === "style") el.style.cssText = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    el.append(child instanceof Node ? child : String(child));
  }
  return el;
}

// ------------------------------------------------------------------ API

async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(path, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : {},
    body: body !== undefined ? JSON.stringify(body) : undefined,
    credentials: "same-origin",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth/")) {
      state.user = null;
      renderAccount();
      openAuth("login", data.message);
    }
    const err = new Error(data.message || `Erro ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return data;
}

function qs(params) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== "" && v != null && v !== false) p.set(k, v);
  return p.toString();
}

let toastTimer;
function toast(message, isError = false) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 3200);
}

// ------------------------------------------------------------------ capa / pôster

function hueFor(text) {
  let hash = 0;
  for (const ch of text) hash = (hash * 31 + ch.codePointAt(0)) >>> 0;
  return hash % 360;
}

function coverBackground(work) {
  const hue = hueFor(work.title);
  return `background: linear-gradient(160deg, hsl(${hue} 65% 42%), hsl(${(hue + 50) % 360} 70% 18%) 70%, #0a1020);`;
}

function cover(work, { badges = true } = {}) {
  const el = h("span", { class: "poster", style: coverBackground(work) }, h("span", { class: "poster-title" }, work.title));
  if (work.cover_url) {
    const img = h("img", { src: work.cover_url, alt: `Capa de ${work.title}`, loading: "lazy", referrerpolicy: "no-referrer" });
    img.addEventListener("load", () => {
      // O Open Library devolve uma imagem de 1px quando não há capa
      if (img.naturalWidth < 10) img.remove();
      else el.querySelector(".poster-title")?.remove();
    });
    img.addEventListener("error", () => img.remove());
    el.prepend(img);
  }
  if (badges) {
    if (work.in_theaters) el.append(h("span", { class: "badge" }, "Em cartaz"));
    else if (!state.kind) el.append(h("span", { class: "badge", style: "background:rgba(10,16,32,.85)" }, KIND[work.kind].icon));
    if (work.avg_rating != null) el.append(h("span", { class: "score" }, `★ ${work.avg_rating.toFixed(1)}`));
    if (work.my_status) {
      el.append(h("span", { class: "mine", title: statusLabel(work.kind, work.my_status) }, STATUS_ICON[work.my_status]));
    }
  }
  return el;
}

function card(work) {
  const meta = [work.year, work.genre || KIND[work.kind].one].filter(Boolean).join(" · ");
  return h(
    "button",
    { class: "card", type: "button", onclick: () => openWork(work.id), "aria-label": `${KIND[work.kind].one}: ${work.title}` },
    cover(work),
    h("span", { class: "card-title" }, work.title),
    h("span", { class: "card-meta" }, meta)
  );
}

function fillCards(container, works, empty) {
  container.replaceChildren(...(works.length ? works.map(card) : [h("div", { class: "empty" }, empty)]));
}

// ------------------------------------------------------------------ conta

function renderAccount() {
  const box = $("#account");
  if (!state.user) {
    box.replaceChildren(h("button", { class: "btn primary", type: "button", onclick: () => openAuth("login") }, "Entrar"));
    return;
  }
  const name = state.user.username;
  const menu = h(
    "details",
    { class: "user-menu" },
    h("summary", {}, h("span", { class: "avatar" }, name[0].toUpperCase()), h("span", {}, name)),
    h("div", { class: "menu" },
      h("a", { href: "#/minha-lista" }, "Minha lista"),
      h("button", { type: "button", onclick: logout }, "Sair"))
  );
  menu.addEventListener("click", (ev) => { if (ev.target.closest(".menu")) menu.open = false; });
  box.replaceChildren(menu);
}

function openAuth(mode = "login", message) {
  setAuthMode(mode);
  $("#auth-form").reset();
  showFormError("#auth-error", message && message !== "Entre na sua conta para continuar." ? message : "");
  $("#auth-hint").textContent = message || "Entre para dar notas e montar sua lista.";
  const dialog = $("#auth-dialog");
  if (!dialog.open) dialog.showModal();
  $("#auth-username").focus();
}

function setAuthMode(mode) {
  state.authMode = mode;
  for (const tab of document.querySelectorAll("#auth-dialog .tab")) tab.classList.toggle("active", tab.dataset.mode === mode);
  $("#auth-submit").textContent = mode === "login" ? "Entrar" : "Criar conta";
  $("#auth-password").autocomplete = mode === "login" ? "current-password" : "new-password";
}

function showFormError(selector, message) {
  const el = $(selector);
  el.textContent = message || "";
  el.hidden = !message;
}

async function submitAuth(ev) {
  ev.preventDefault();
  const body = { username: $("#auth-username").value.trim(), password: $("#auth-password").value };
  const path = state.authMode === "login" ? "/auth/login" : "/auth/register";
  try {
    const data = await api(path, { method: "POST", body });
    state.user = data.user;
    $("#auth-dialog").close();
    renderAccount();
    toast(state.authMode === "login" ? `Bem-vindo de volta, ${data.user.username}!` : `Conta criada. Olá, ${data.user.username}!`);
    await refresh();
  } catch (err) {
    showFormError("#auth-error", err.message);
  }
}

async function logout() {
  await api("/auth/logout", { method: "POST" }).catch(() => {});
  state.user = null;
  renderAccount();
  toast("Você saiu da sua conta.");
  await refresh();
}

// ------------------------------------------------------------------ rotas e tipo

function currentRoute() {
  const hash = location.hash.replace(/^#\/?/, "");
  if (hash.startsWith("catalogo")) return "catalog";
  if (hash.startsWith("minha-lista")) return "list";
  return "home";
}

function setKind(kind) {
  state.kind = kind;
  localStorage.setItem("bookmovie.kind", kind);
  state.catalog.page = 1;
  state.catalog.genre = "";
  if (kind === "book") state.catalog.inTheaters = false;
  state.listPage = 1;
  refresh();
}

async function refresh() {
  state.route = currentRoute();
  for (const link of document.querySelectorAll(".nav a")) link.classList.toggle("active", link.dataset.route === state.route);
  for (const btn of document.querySelectorAll(".kind-switch button")) {
    const on = btn.dataset.kind === state.kind;
    btn.classList.toggle("on", on);
    btn.setAttribute("aria-checked", on ? "true" : "false");
  }
  $("#view-home").hidden = state.route !== "home";
  $("#view-catalog").hidden = state.route !== "catalog";
  $("#view-list").hidden = state.route !== "list";
  try {
    if (state.route === "home") await renderHome();
    else if (state.route === "catalog") await renderCatalog();
    else await renderList();
  } catch (err) {
    if (err.status !== 401) toast(err.message, true);
  }
}

// ------------------------------------------------------------------ início

/** Prateleiras do início para cada tipo selecionado. */
function shelvesFor(kind) {
  const movieShelves = [
    { title: "Em cartaz", params: { kind: "movie", in_theaters: 1, sort: "year", order: "desc" }, empty: "Nenhum filme em cartaz no momento.", go: { inTheaters: true, sort: "year:desc" }, goKind: "movie" },
    { title: kind ? "Lançamentos recentes" : "Lançamentos em filmes", params: { kind: "movie", sort: "year", order: "desc" }, empty: "Nenhum filme no catálogo ainda.", go: { sort: "year:desc" }, goKind: "movie" },
  ];
  const bookShelves = [
    { title: kind ? "Adicionados recentemente" : "Livros adicionados recentemente", params: { kind: "book", sort: "id", order: "desc" }, empty: "bookEmpty", go: { sort: "id:desc" }, goKind: "book" },
  ];
  const top = { title: "Mais bem avaliados", params: { kind, sort: "rating", order: "desc" }, empty: "Ainda não há notas. Avalie e apareça aqui!", go: { sort: "rating:desc" }, goKind: kind, ratedOnly: true };
  if (kind === "movie") return [...movieShelves, top];
  if (kind === "book") return [...bookShelves, top, { title: "Clássicos", params: { kind: "book", sort: "year", order: "asc" }, empty: "bookEmpty", go: { sort: "year:asc" }, goKind: "book" }];
  return [...movieShelves, ...bookShelves, top];
}

function bookEmptyState() {
  return h("div", { class: "empty" },
    "Nenhum livro no catálogo ainda. ",
    h("button", { class: "btn small primary", type: "button", onclick: () => openAdd("search", "openlibrary") }, "📖 Buscar livros"));
}

async function renderHome() {
  const shelves = shelvesFor(state.kind);
  const results = await Promise.all(
    shelves.map((s) => api(`/works?${qs({ ...s.params, page: 1, per_page: 20 })}`))
  );

  const container = $("#shelves");
  container.replaceChildren(
    ...shelves.map((shelf, i) => {
      let items = results[i].items;
      if (shelf.ratedOnly) items = items.filter((w) => w.avg_rating != null);
      const row = h("div", { class: "row" });
      if (!items.length && shelf.empty === "bookEmpty") row.replaceChildren(bookEmptyState());
      else fillCards(row, items, shelf.empty);
      const seeAll = h("a", {
        href: "#/catalogo",
        onclick: () => {
          Object.assign(state.catalog, { page: 1, q: "", genre: "", year: "", inTheaters: false, sort: "id:desc" }, shelf.go);
          if (shelf.goKind !== state.kind) { state.kind = shelf.goKind; localStorage.setItem("bookmovie.kind", state.kind); }
        },
      }, "Ver todos");
      return h("section", { class: "shelf" }, h("div", { class: "shelf-head" }, h("h2", {}, shelf.title), seeAll), row);
    })
  );

  // Destaque: um filme em cartaz; na aba Livros, o livro mais recente do catálogo
  const featured =
    state.kind === "book"
      ? results[0].items[0]
      : results[0].items[0] || results.flatMap((r) => r.items)[0];
  renderHero(featured);
  maybeSyncNowPlaying();
}

/** Atualiza "Em cartaz" pelo TMDB quando a última sincronia tem mais de 12 h (no máximo 1 vez por visita). */
async function maybeSyncNowPlaying() {
  if (!state.config.tmdb_enabled || state.syncTried) return;
  const last = state.config.now_playing_synced_at ? Date.parse(state.config.now_playing_synced_at) : 0;
  if (Date.now() - last < 12 * 3600 * 1000) return;
  state.syncTried = true;
  try {
    const result = await api("/tmdb/sync-now-playing", { method: "POST", body: {} });
    if (result.synced_at) state.config.now_playing_synced_at = result.synced_at;
    if (result.updated) {
      toast(`Em cartaz atualizado: ${result.count} filmes nos cinemas.`);
      if (state.route === "home") renderHome();
    }
  } catch {
    /* sem rede ou TMDB fora do ar: a tela segue com o que já tem */
  }
}

function renderHero(work) {
  const hero = $("#hero");
  if (!work) {
    hero.replaceChildren(
      h("div", { class: "hero-content" },
        h("span", { class: "kicker" }, "Bem-vindo"),
        h("h1", {}, state.kind === "book" ? "Sua estante de livros" : "Seu catálogo de filmes e livros"),
        h("p", {}, state.kind === "book"
          ? "Busque livros no Open Library e monte sua estante: o que quer ler, o que está lendo e o que já leu."
          : "Busque filmes no TMDB e livros no Open Library para começar."),
        h("div", { class: "actions" },
          h("button", { class: "btn primary", type: "button", onclick: () => openAdd("search", state.kind === "book" ? "openlibrary" : undefined) }, state.kind === "book" ? "📖 Buscar livros" : "+ Adicionar")))
    );
    return;
  }
  const k = KIND[work.kind];
  const bg = h("div", { class: "hero-bg", style: coverBackground(work) });
  const heroImage = work.backdrop_url || work.cover_url;
  if (heroImage) bg.style.backgroundImage = `url("${encodeURI(heroImage)}")`;
  const kicker = work.in_theaters ? "Em cartaz nos cinemas" : work.kind === "book" ? "Livro em destaque" : "Lançamento";
  hero.replaceChildren(
    bg,
    h("div", { class: "hero-content" },
      h("span", { class: "kicker" }, kicker),
      h("h1", {}, work.title),
      h("div", { class: "meta" },
        [work.year, work.genre, `${k.creator}: ${work.creator}`].filter(Boolean).join(" · "),
        work.avg_rating != null ? `  ·  ★ ${work.avg_rating.toFixed(1)}` : ""),
      work.synopsis ? h("p", { class: "clamp" }, work.synopsis) : null,
      h("div", { class: "actions" },
        h("button", { class: "btn primary", type: "button", onclick: () => openWork(work.id) }, "Ver detalhes"),
        work.my_status
          ? h("button", { class: "btn ghost", type: "button", onclick: () => openWork(work.id) }, `${STATUS_ICON[work.my_status]} ${k.status[work.my_status]}`)
          : h("button", { class: "btn ghost", type: "button", onclick: () => setEntry(work.id, { status: "want" }) }, `+ ${k.status.want}`)))
  );
}

// ------------------------------------------------------------------ catálogo

async function loadGenres() {
  const stats = await api(`/works/stats?${qs({ kind: state.kind })}`);
  const genres = Object.keys(stats.by_genre).sort((a, b) => a.localeCompare(b, "pt-BR"));
  const select = $("#f-genre");
  const selected = state.catalog.genre;
  select.replaceChildren(h("option", { value: "" }, "Todos os gêneros"), ...genres.map((g) => h("option", { value: g }, g)));
  select.value = genres.includes(selected) ? selected : "";
  $("#genre-options").replaceChildren(...genres.map((g) => h("option", { value: g })));
}

async function renderCatalog() {
  const c = state.catalog;
  $("#catalog-title").textContent = state.kind ? KIND[state.kind].many : "Catálogo";
  $("#f-year").value = c.year;
  $("#f-sort").value = c.sort;
  $("#f-theaters").checked = c.inTheaters;
  $("#f-theaters-wrap").hidden = state.kind === "book";
  const chip = $("#f-query");
  chip.hidden = !c.q;
  chip.replaceChildren(`Busca: “${c.q}”`, h("button", {
    type: "button", "aria-label": "Limpar busca",
    onclick: () => { c.q = ""; $("#search").value = ""; c.page = 1; renderCatalog(); },
  }, "✕"));

  await loadGenres();
  const [sort, order] = c.sort.split(":");
  const data = await api(`/works?${qs({
    kind: state.kind, q: c.q, genre: c.genre, year: c.year,
    in_theaters: c.inTheaters && state.kind !== "book" ? 1 : "",
    sort, order, page: c.page, per_page: PER_PAGE,
  })}`);

  const grid = $("#catalog-grid");
  if (!data.items.length && state.kind === "book" && !c.q && !c.genre && !c.year) grid.replaceChildren(bookEmptyState());
  else fillCards(grid, data.items, "Nada encontrado com esses filtros.");
  renderPager($("#catalog-pager"), data, (page) => { c.page = page; renderCatalog(); });
}

function renderPager(container, data, go) {
  const pages = Math.max(1, Math.ceil(data.total / data.per_page));
  if (pages <= 1) { container.replaceChildren(); return; }
  container.replaceChildren(
    h("button", { class: "btn ghost small", type: "button", disabled: data.page <= 1, onclick: () => go(data.page - 1) }, "‹ Anterior"),
    h("span", {}, `Página ${data.page} de ${pages}`),
    h("button", { class: "btn ghost small", type: "button", disabled: data.page >= pages, onclick: () => go(data.page + 1) }, "Próxima ›")
  );
}

function bindCatalogFilters() {
  const c = state.catalog;
  $("#f-genre").addEventListener("change", (e) => { c.genre = e.target.value; c.page = 1; renderCatalog(); });
  $("#f-year").addEventListener("input", (e) => { c.year = e.target.value; c.page = 1; renderCatalog(); });
  $("#f-sort").addEventListener("change", (e) => { c.sort = e.target.value; c.page = 1; renderCatalog(); });
  $("#f-theaters").addEventListener("change", (e) => { c.inTheaters = e.target.checked; c.page = 1; renderCatalog(); });
  $("#search-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    c.q = $("#search").value.trim();
    c.page = 1;
    if (state.route !== "catalog") location.hash = "#/catalogo";
    else renderCatalog();
  });
  for (const btn of document.querySelectorAll(".kind-switch button")) {
    btn.addEventListener("click", () => setKind(btn.dataset.kind));
  }
}

// ------------------------------------------------------------------ minha lista

async function renderList() {
  const box = $("#list-content");
  if (!state.user) {
    box.replaceChildren(
      h("div", { class: "login-wall" },
        h("h2", {}, "Sua lista de filmes e livros"),
        h("p", {}, "Entre na sua conta para guardar o que quer ver ou ler, marcar o que já terminou e dar suas notas."),
        h("button", { class: "btn primary", type: "button", onclick: () => openAuth("login") }, "Entrar"),
        " ",
        h("button", { class: "btn ghost", type: "button", onclick: () => openAuth("register") }, "Criar conta"))
    );
    return;
  }

  const filter = state.listTab ? { status: state.listTab } : { mine: 1 };
  const [stats, data] = await Promise.all([
    api(`/me/stats?${qs({ kind: state.kind })}`),
    api(`/works?${qs({ ...filter, kind: state.kind, sort: "title", order: "asc", page: state.listPage, per_page: PER_PAGE })}`),
  ]);
  const total = Object.values(stats.by_status).reduce((a, b) => a + b, 0);

  const stat = (value, label) => h("div", { class: "stat" }, h("strong", {}, value), h("span", {}, label));
  const tab = (value, label, count) =>
    h("button", {
      class: `btn small ${state.listTab === value ? "on" : "ghost"}`, type: "button",
      onclick: () => { state.listTab = value; state.listPage = 1; renderList(); },
    }, `${label} (${count})`);

  const doneStats = state.kind
    ? [stat(stats.by_status.done, KIND[state.kind].doneStat)]
    : [stat(stats.by_kind.movie.done, KIND.movie.doneStat), stat(stats.by_kind.book.done, KIND.book.doneStat)];

  const grid = h("div", { class: "grid" });
  const pager = h("div", { class: "pager" });
  fillCards(grid, data.items, state.listTab
    ? `Nada em “${statusLabel(state.kind, state.listTab)}”.`
    : "Sua lista está vazia. Abra um filme ou livro e adicione à lista.");
  renderPager(pager, data, (page) => { state.listPage = page; renderList(); });

  box.replaceChildren(
    h("div", { class: "stats-row" },
      ...doneStats,
      stat(stats.by_status.want, "na lista"),
      stat(stats.rated, "avaliados"),
      stat(stats.average_rating != null ? `★ ${stats.average_rating.toFixed(1)}` : "—", "sua nota média")),
    h("div", { class: "list-tabs" },
      tab("", "Todos", total),
      ...["want", "in_progress", "done"].map((s) => tab(s, statusLabel(state.kind, s), stats.by_status[s]))),
    grid,
    pager
  );
}

// ------------------------------------------------------------------ detalhes

async function openWork(id) {
  try {
    state.current = await api(`/works/${id}`);
    renderDetail();
    const dialog = $("#work-dialog");
    if (!dialog.open) dialog.showModal();
  } catch (err) {
    toast(err.message, true);
  }
}

function starWidget(rating, onPick) {
  const pct = (value) => `${(value ?? 0) * 10}%`;
  const fill = h("span", { class: "fill" }, "★★★★★");
  fill.style.width = pct(rating);
  const label = h("span", { class: "rating-value" }, rating != null ? `${rating}/10` : "—");
  const valueAt = (ev, el) => {
    const rect = el.getBoundingClientRect();
    return Math.min(10, Math.max(1, Math.ceil(((ev.clientX - rect.left) / rect.width) * 10)));
  };
  const stars = h("span", {
    class: "stars", role: "slider", tabindex: "0",
    "aria-label": "Sua nota", "aria-valuemin": "0", "aria-valuemax": "10", "aria-valuenow": rating ?? 0,
    onmousemove: (ev) => { const v = valueAt(ev, stars); fill.style.width = pct(v); label.textContent = `${v}/10`; },
    onmouseleave: () => { fill.style.width = pct(rating); label.textContent = rating != null ? `${rating}/10` : "—"; },
    onclick: (ev) => onPick(valueAt(ev, stars)),
    onkeydown: (ev) => {
      const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[ev.key];
      if (!step) return;
      ev.preventDefault();
      onPick(Math.min(10, Math.max(1, Math.round(rating ?? 0) + step)));
    },
  }, h("span", { class: "bg" }, "★★★★★"), fill);
  return [stars, label];
}

function renderDetail() {
  const w = state.current;
  const k = KIND[w.kind];

  const community = h("div", { class: "community" },
    w.avg_rating != null
      ? [h("strong", {}, `★ ${w.avg_rating.toFixed(1)}`), `média de ${w.ratings_count} ${w.ratings_count === 1 ? "nota" : "notas"}`]
      : "Ainda sem notas da comunidade.");

  let personal;
  if (!state.user) {
    personal = h("div", { class: "login-cta" },
      h("span", {}, "Entre para dar sua nota e adicionar à sua lista."),
      h("button", { class: "btn primary small", type: "button", onclick: () => openAuth("login") }, "Entrar"));
  } else {
    const statusButtons = ["want", "in_progress", "done"].map((value) =>
      h("button", {
        class: `btn small toggle ${w.my_status === value ? "on" : ""}`, type: "button",
        "aria-pressed": w.my_status === value ? "true" : "false",
        onclick: () => setEntry(w.id, { status: value }),
      }, `${STATUS_ICON[value]} ${k.status[value]}`));
    if (w.my_status) {
      statusButtons.push(h("button", { class: "btn small ghost", type: "button", onclick: () => removeEntry(w.id) }, "Remover da lista"));
    }
    personal = h("div", { style: "display:grid;gap:1rem" },
      h("div", {}, h("div", { class: "section-label" }, "Minha lista"), h("div", { class: "status-buttons", style: "margin-top:.5rem" }, statusButtons)),
      h("div", {},
        h("div", { class: "section-label" }, "Minha nota"),
        h("div", { class: "rating-row", style: "margin-top:.4rem" },
          ...starWidget(w.my_rating, (value) => setEntry(w.id, { rating: value })),
          w.my_rating != null
            ? h("button", { class: "btn small ghost", type: "button", onclick: () => setEntry(w.id, { rating: null }) }, "Limpar nota")
            : null)));
  }

  const meta = [w.year, w.genre, `${k.creator}: ${w.creator}`, w.pages ? `${w.pages} páginas` : null].filter(Boolean).join(" · ");
  const sourceLink = {
    openlibrary: ["Open Library", `https://openlibrary.org${w.external_id}`],
    tmdb: ["TMDB", `https://www.themoviedb.org/movie/${w.external_id}`],
  }[w.source];
  const source = sourceLink
    ? h("div", { class: "source" }, "Dados: ", h("a", { href: sourceLink[1], target: "_blank", rel: "noopener" }, sourceLink[0]))
    : null;

  const manage = state.user
    ? h("div", { class: "manage" },
        h("button", { class: "btn small ghost", type: "button", onclick: () => openEditor(w) }, "Editar"),
        h("button", { class: "btn small danger", type: "button", onclick: () => deleteWork(w) }, "Excluir do catálogo"))
    : null;

  $("#work-detail").replaceChildren(
    h("div", { class: "detail" },
      cover(w, { badges: false }),
      h("div", { class: "detail-body" },
        h("div", {},
          h("span", { class: "kind-tag" }, `${k.icon} ${k.one}`),
          w.in_theaters ? h("span", { class: "chip", style: "color:var(--accent-2);margin-left:.5rem" }, "🎟 Em cartaz") : null,
          h("h2", { style: "margin-top:.4rem" }, w.title),
          h("div", { class: "meta" }, meta)),
        community,
        w.synopsis ? h("p", { class: "synopsis" }, w.synopsis) : null,
        personal,
        source,
        manage))
  );
}

async function setEntry(id, body) {
  if (!state.user) { openAuth("login"); return; }
  try {
    const work = await api(`/me/works/${id}`, { method: "PUT", body });
    if (state.current?.id === id) { state.current = work; renderDetail(); }
    if ("status" in body) toast(`“${work.title}” em ${KIND[work.kind].status[work.my_status]}.`);
    else if (body.rating != null) toast(`Você deu ${body.rating}/10 para “${work.title}”.`);
    else toast("Nota removida.");
    refresh();
  } catch (err) {
    if (err.status !== 401) toast(err.message, true);
  }
}

async function removeEntry(id) {
  try {
    const work = await api(`/me/works/${id}`, { method: "DELETE" });
    if (state.current?.id === id) { state.current = work; renderDetail(); }
    toast(`“${work.title}” saiu da sua lista.`);
    refresh();
  } catch (err) {
    if (err.status !== 401) toast(err.message, true);
  }
}

// ------------------------------------------------------------------ adicionar / editar

const SEARCH_SOURCES = {
  tmdb: {
    path: "/external/movies/search",
    name: "TMDB",
    placeholder: "Título do filme…",
    hint: ["Os dados, pôsteres e sinopses vêm do ", h("a", { href: "https://www.themoviedb.org", target: "_blank", rel: "noopener" }, "TMDB"), ", em português."],
    empty: "Nenhum filme encontrado. Tente o título original ou em português.",
  },
  openlibrary: {
    path: "/external/books/search",
    name: "Open Library",
    placeholder: "Título, autor ou ISBN…",
    hint: ["Os dados e capas vêm do ", h("a", { href: "https://openlibrary.org", target: "_blank", rel: "noopener" }, "Open Library"), ". A busca pode levar alguns segundos."],
    empty: "Nenhum livro encontrado. Tente outro título ou o nome do autor.",
  },
};

/** Mostra a aba de busca (de filmes ou livros) ou o formulário manual. */
function showPane(pane, source) {
  if (pane === "search") state.searchSource = source || state.searchSource;
  for (const tab of document.querySelectorAll("#add-tabs .tab")) {
    const on = tab.dataset.pane === pane && (pane !== "search" || tab.dataset.source === state.searchSource);
    tab.classList.toggle("active", on);
  }
  $("#pane-search").hidden = pane !== "search";
  $("#edit-form").hidden = pane !== "manual";
  if (pane === "search") {
    const src = SEARCH_SOURCES[state.searchSource];
    $("#ol-query").placeholder = src.placeholder;
    $("#search-hint").replaceChildren(...src.hint.map((n) => (n instanceof Node ? n.cloneNode(true) : n)));
    $("#ol-results").replaceChildren();
    $("#ol-query").focus();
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

function fillEditor(work) {
  setFormKind(work?.kind ?? (state.kind || "movie"));
  $("#e-title").value = work?.title ?? "";
  $("#e-creator").value = work?.creator ?? "";
  $("#e-year").value = work?.year ?? "";
  $("#e-genre").value = work?.genre ?? "";
  $("#e-cover").value = work?.cover_url ?? "";
  $("#e-pages").value = work?.pages ?? "";
  $("#e-synopsis").value = work?.synopsis ?? "";
  $("#e-theaters").checked = work?.in_theaters ?? false;
  showFormError("#edit-error", "");
}

/** Abre o diálogo de adicionar. Sem argumentos, escolhe a busca pelo tipo selecionado no topo. */
function openAdd(pane = "search", source) {
  if (!state.user) { openAuth("login", "Entre na sua conta para adicionar ao catálogo."); return; }
  const tmdbOn = state.config.tmdb_enabled;
  $("#add-tabs [data-source=tmdb]").hidden = !tmdbOn;
  if (!source) source = state.kind === "book" || !tmdbOn ? "openlibrary" : "tmdb";
  if (source === "tmdb" && !tmdbOn) pane = "manual";
  state.editingId = null;
  $("#edit-title").textContent = "Adicionar ao catálogo";
  $("#add-tabs").hidden = false;
  fillEditor(null);
  $("#work-dialog").close();
  $("#edit-dialog").showModal();
  showPane(pane, source);
}

function openEditor(work) {
  if (!state.user) { openAuth("login"); return; }
  state.editingId = work.id;
  $("#edit-title").textContent = `Editar ${KIND[work.kind].one.toLowerCase()}`;
  $("#add-tabs").hidden = true;
  fillEditor(work);
  $("#work-dialog").close();
  $("#edit-dialog").showModal();
  showPane("manual");
}

async function submitEditor(ev) {
  ev.preventDefault();
  const num = (sel) => ($(sel).value === "" ? null : Number($(sel).value));
  const kind = $("#e-kind").value;
  const body = {
    kind,
    title: $("#e-title").value,
    creator: $("#e-creator").value,
    year: num("#e-year"),
    genre: $("#e-genre").value,
    cover_url: $("#e-cover").value,
    synopsis: $("#e-synopsis").value,
    pages: kind === "book" ? num("#e-pages") : null,
    in_theaters: kind === "movie" && $("#e-theaters").checked,
  };
  const id = state.editingId;
  try {
    const work = await api(id ? `/works/${id}` : "/works", { method: id ? "PUT" : "POST", body });
    $("#edit-dialog").close();
    toast(id ? "Alterações salvas." : `“${work.title}” adicionado ao catálogo.`);
    await refresh();
    openWork(work.id);
  } catch (err) {
    showFormError("#edit-error", err.message);
  }
}

async function searchExternal(ev) {
  ev.preventDefault();
  const source = state.searchSource;
  const src = SEARCH_SOURCES[source];
  const q = $("#ol-query").value.trim();
  const box = $("#ol-results");
  box.replaceChildren(h("div", { class: "empty" }, `Buscando no ${src.name}…`));
  try {
    const { results } = await api(`${src.path}?${qs({ q })}`);
    if (state.searchSource !== source) return; // trocou de aba durante a busca
    if (!results.length) {
      box.replaceChildren(h("div", { class: "empty" }, src.empty));
      return;
    }
    box.replaceChildren(...results.map(resultItem));
  } catch (err) {
    box.replaceChildren(h("div", { class: "empty" }, err.message));
  }
}

function resultItem(item) {
  const action = item.in_catalog_id
    ? h("button", { class: "btn small ghost", type: "button", onclick: () => { $("#edit-dialog").close(); openWork(item.in_catalog_id); } }, "Abrir")
    : h("button", { class: "btn small primary", type: "button", onclick: (ev) => importExternal(item, ev.currentTarget) }, "+ Adicionar");
  const original = item.original_title && item.original_title !== item.title ? item.original_title : null;
  return h("div", { class: "ol-item" },
    cover({ ...item, avg_rating: null }, { badges: false }),
    h("div", { class: "info" },
      h("strong", {}, item.title),
      h("span", {}, [item.creator, item.year, item.genre, original].filter(Boolean).join(" · "))),
    action);
}

async function importExternal(item, button) {
  button.disabled = true;
  button.textContent = "Adicionando…";
  try {
    const work = await api("/works/import", { method: "POST", body: { source: item.source, external_id: item.external_id } });
    item.in_catalog_id = work.id;
    button.replaceWith(resultItem(item).lastChild);
    toast(`“${work.title}” adicionado ao catálogo.`);
    refresh();
  } catch (err) {
    button.disabled = false;
    button.textContent = "+ Adicionar";
    if (err.status !== 401) toast(err.message, true);
  }
}

async function deleteWork(work) {
  if (!confirm(`Excluir “${work.title}” do catálogo? As notas e listas de todos os usuários para essa obra também serão apagadas.`)) return;
  try {
    await api(`/works/${work.id}`, { method: "DELETE" });
    $("#work-dialog").close();
    toast("Excluído do catálogo.");
    refresh();
  } catch (err) {
    toast(err.message, true);
  }
}

// ------------------------------------------------------------------ início da página

function bindDialogs() {
  for (const dialog of document.querySelectorAll("dialog")) {
    dialog.addEventListener("click", (ev) => {
      if (ev.target.closest("[data-close]")) { dialog.close(); return; }
      // Clique no fundo escuro (fora da caixa) fecha o diálogo
      const r = dialog.getBoundingClientRect();
      const outside = ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom;
      if (ev.target === dialog && outside) dialog.close();
    });
  }
  for (const tab of document.querySelectorAll("#auth-dialog .tab")) {
    tab.addEventListener("click", () => { setAuthMode(tab.dataset.mode); showFormError("#auth-error", ""); });
  }
  for (const tab of document.querySelectorAll("#add-tabs .tab")) {
    tab.addEventListener("click", () => showPane(tab.dataset.pane, tab.dataset.source));
  }
  $("#e-kind").addEventListener("change", (e) => setFormKind(e.target.value));
  $("#auth-form").addEventListener("submit", submitAuth);
  $("#edit-form").addEventListener("submit", submitEditor);
  $("#ol-form").addEventListener("submit", searchExternal);
  $("#add-work").addEventListener("click", () => openAdd());
}

async function init() {
  bindDialogs();
  bindCatalogFilters();
  window.addEventListener("hashchange", refresh);
  try {
    [state.user, state.config] = await Promise.all([api("/auth/me").then((d) => d.user), api("/config")]);
  } catch {
    state.user = null;
  }
  renderAccount();
  await refresh();
}

init();
