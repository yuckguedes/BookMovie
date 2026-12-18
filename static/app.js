"use strict";

const STATUS_LABEL = { plan_to_watch: "Quero ver", watching: "Assistindo", watched: "Assistido" };
const STATUS_ICON = { plan_to_watch: "🔖", watching: "▶", watched: "✓" };
const CATALOG_PER_PAGE = 24;

const state = {
  user: null,
  route: "home",
  catalog: { page: 1, q: "", genre: "", year: "", inTheaters: false, sort: "id:asc" },
  listTab: "",
  listPage: 1,
  current: null, // filme aberto no diálogo de detalhes
  editingId: null,
  authMode: "login",
};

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

async function api(path, { method = "GET", body, quiet401 = false } = {}) {
  const res = await fetch(path, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : {},
    body: body !== undefined ? JSON.stringify(body) : undefined,
    credentials: "same-origin",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && !quiet401 && !path.startsWith("/auth/")) {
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

// ------------------------------------------------------------------ pôster

function hueFor(text) {
  let hash = 0;
  for (const ch of text) hash = (hash * 31 + ch.codePointAt(0)) >>> 0;
  return hash % 360;
}

function posterBackground(movie) {
  const hue = hueFor(movie.title);
  return `background: linear-gradient(160deg, hsl(${hue} 65% 42%), hsl(${(hue + 50) % 360} 70% 18%) 70%, #0a1020);`;
}

function poster(movie, { showTitle = true, badges = true } = {}) {
  const el = h("span", { class: "poster", style: posterBackground(movie) });
  if (showTitle) el.append(h("span", { class: "poster-title" }, movie.title));
  if (movie.poster_url) {
    const img = h("img", { src: movie.poster_url, alt: `Pôster de ${movie.title}`, loading: "lazy", referrerpolicy: "no-referrer" });
    img.addEventListener("load", () => el.querySelector(".poster-title")?.remove());
    img.addEventListener("error", () => img.remove());
    el.prepend(img);
  }
  if (badges) {
    if (movie.in_theaters) el.append(h("span", { class: "badge" }, "Em cartaz"));
    if (movie.avg_rating != null) el.append(h("span", { class: "score" }, `★ ${movie.avg_rating.toFixed(1)}`));
    if (movie.my_status) {
      el.append(h("span", { class: "mine", title: STATUS_LABEL[movie.my_status] }, STATUS_ICON[movie.my_status]));
    }
  }
  return el;
}

function card(movie) {
  return h(
    "button",
    { class: "card", type: "button", onclick: () => openMovie(movie.id), "aria-label": `${movie.title} (${movie.year})` },
    poster(movie),
    h("span", { class: "card-title" }, movie.title),
    h("span", { class: "card-meta" }, `${movie.year} · ${movie.genre}`)
  );
}

function fillCards(container, movies, emptyMessage) {
  container.replaceChildren(
    ...(movies.length ? movies.map(card) : [h("div", { class: "empty" }, emptyMessage)])
  );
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
    h(
      "div",
      { class: "menu" },
      h("a", { href: "#/minha-lista" }, "Minha lista"),
      h("button", { type: "button", onclick: logout }, "Sair")
    )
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
  for (const tab of document.querySelectorAll("#auth-dialog .tab")) {
    tab.classList.toggle("active", tab.dataset.mode === mode);
  }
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

// ------------------------------------------------------------------ rotas

function currentRoute() {
  const hash = location.hash.replace(/^#\/?/, "");
  if (hash.startsWith("catalogo")) return "catalog";
  if (hash.startsWith("minha-lista")) return "list";
  return "home";
}

async function refresh() {
  state.route = currentRoute();
  for (const link of document.querySelectorAll(".nav a")) {
    link.classList.toggle("active", link.dataset.route === state.route);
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

async function renderHome() {
  const page = { page: 1, per_page: 20 };
  const [theaters, recent, top] = await Promise.all([
    api(`/movies?${qs({ ...page, in_theaters: 1, sort: "year", order: "desc" })}`),
    api(`/movies?${qs({ ...page, sort: "year", order: "desc" })}`),
    api(`/movies?${qs({ ...page, sort: "rating", order: "desc" })}`),
  ]);
  const rated = top.items.filter((m) => m.avg_rating != null);

  renderHero(theaters.items[0] || recent.items[0]);
  fillCards($("#row-theaters"), theaters.items, "Nenhum filme em cartaz no momento.");
  fillCards($("#row-recent"), recent.items, "O catálogo ainda está vazio.");
  fillCards($("#row-top"), rated, "Ainda não há notas. Assista, avalie e apareça aqui!");
}

function renderHero(movie) {
  const hero = $("#hero");
  if (!movie) {
    hero.replaceChildren(
      h("div", { class: "hero-content" },
        h("span", { class: "kicker" }, "Bem-vindo"),
        h("h1", {}, "Seu catálogo de filmes"),
        h("p", {}, "Adicione filmes ao catálogo para começar."))
    );
    return;
  }
  const bg = h("div", { class: "hero-bg", style: posterBackground(movie) });
  if (movie.poster_url) bg.style.backgroundImage = `url("${encodeURI(movie.poster_url)}")`;
  hero.replaceChildren(
    bg,
    h("div", { class: "hero-content" },
      h("span", { class: "kicker" }, movie.in_theaters ? "Em cartaz nos cinemas" : "Lançamento"),
      h("h1", {}, movie.title),
      h("div", { class: "meta" },
        [movie.year, movie.genre, `Direção: ${movie.director}`].join(" · "),
        movie.avg_rating != null ? `  ·  ★ ${movie.avg_rating.toFixed(1)}` : ""),
      movie.synopsis ? h("p", {}, movie.synopsis) : null,
      h("div", { class: "actions" },
        h("button", { class: "btn primary", type: "button", onclick: () => openMovie(movie.id) }, "Ver detalhes"),
        movie.my_status
          ? h("button", { class: "btn ghost", type: "button", onclick: () => openMovie(movie.id) }, `${STATUS_ICON[movie.my_status]} ${STATUS_LABEL[movie.my_status]}`)
          : h("button", { class: "btn ghost", type: "button", onclick: () => setEntry(movie.id, { status: "plan_to_watch" }) }, "+ Quero ver"))
    )
  );
}

// ------------------------------------------------------------------ catálogo

async function loadGenres() {
  const stats = await api("/movies/stats");
  const genres = Object.keys(stats.by_genre).sort((a, b) => a.localeCompare(b, "pt-BR"));
  const select = $("#f-genre");
  const selected = state.catalog.genre;
  select.replaceChildren(h("option", { value: "" }, "Todos os gêneros"), ...genres.map((g) => h("option", { value: g }, g)));
  select.value = genres.includes(selected) ? selected : "";
  $("#genre-options").replaceChildren(...genres.map((g) => h("option", { value: g })));
}

async function renderCatalog() {
  const c = state.catalog;
  $("#f-year").value = c.year;
  $("#f-sort").value = c.sort;
  $("#f-theaters").checked = c.inTheaters;
  const chip = $("#f-query");
  chip.hidden = !c.q;
  chip.replaceChildren(`Busca: “${c.q}”`, h("button", { type: "button", "aria-label": "Limpar busca", onclick: () => { c.q = ""; $("#search").value = ""; c.page = 1; renderCatalog(); } }, "✕"));

  await loadGenres();
  const [sort, order] = c.sort.split(":");
  const data = await api(`/movies?${qs({
    q: c.q, genre: c.genre, year: c.year, in_theaters: c.inTheaters ? 1 : "",
    sort, order, page: c.page, per_page: CATALOG_PER_PAGE,
  })}`);
  fillCards($("#catalog-grid"), data.items, "Nenhum filme encontrado com esses filtros.");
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

  // Atalhos "Ver todos" das prateleiras do início
  for (const link of document.querySelectorAll("[data-shortcut]")) {
    link.addEventListener("click", () => {
      Object.assign(c, { page: 1, q: "", genre: "", year: "", inTheaters: false, sort: "id:asc" });
      if (link.dataset.shortcut === "theaters") c.inTheaters = true;
      if (link.dataset.shortcut === "recent") c.sort = "year:desc";
      if (link.dataset.shortcut === "top") c.sort = "rating:desc";
      if (state.route === "catalog") renderCatalog();
    });
  }

  $("#search-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    c.q = $("#search").value.trim();
    c.page = 1;
    if (state.route !== "catalog") location.hash = "#/catalogo";
    else renderCatalog();
  });
}

// ------------------------------------------------------------------ minha lista

async function renderList() {
  const box = $("#list-content");
  if (!state.user) {
    box.replaceChildren(
      h("div", { class: "login-wall" },
        h("h2", {}, "Sua lista de filmes"),
        h("p", {}, "Entre na sua conta para guardar o que quer ver, marcar o que já assistiu e dar suas notas."),
        h("button", { class: "btn primary", type: "button", onclick: () => openAuth("login") }, "Entrar"),
        " ",
        h("button", { class: "btn ghost", type: "button", onclick: () => openAuth("register") }, "Criar conta"))
    );
    return;
  }

  const filter = state.listTab ? { status: state.listTab } : { mine: 1 };
  const [stats, data] = await Promise.all([
    api("/me/stats"),
    api(`/movies?${qs({ ...filter, sort: "title", order: "asc", page: state.listPage, per_page: CATALOG_PER_PAGE })}`),
  ]);
  const total = Object.values(stats.by_status).reduce((a, b) => a + b, 0);

  const stat = (value, label) => h("div", { class: "stat" }, h("strong", {}, value), h("span", {}, label));
  const tab = (value, label, count) =>
    h("button", {
      class: `btn small ${state.listTab === value ? "on" : "ghost"}`, type: "button",
      onclick: () => { state.listTab = value; state.listPage = 1; renderList(); },
    }, `${label} (${count})`);

  const grid = h("div", { class: "grid" });
  const pager = h("div", { class: "pager" });
  const emptyText = state.listTab
    ? `Nenhum filme em “${STATUS_LABEL[state.listTab]}”.`
    : "Sua lista está vazia. Abra um filme e marque “Quero ver”.";
  fillCards(grid, data.items, emptyText);
  renderPager(pager, data, (page) => { state.listPage = page; renderList(); });

  box.replaceChildren(
    h("div", { class: "stats-row" },
      stat(stats.by_status.watched, "assistidos"),
      stat(stats.by_status.plan_to_watch, "para ver"),
      stat(stats.rated, "avaliados"),
      stat(stats.average_rating != null ? `★ ${stats.average_rating.toFixed(1)}` : "—", "sua nota média")),
    h("div", { class: "list-tabs" },
      tab("", "Todos", total),
      tab("plan_to_watch", "Quero ver", stats.by_status.plan_to_watch),
      tab("watching", "Assistindo", stats.by_status.watching),
      tab("watched", "Assistidos", stats.by_status.watched)),
    grid,
    pager
  );
}

// ------------------------------------------------------------------ detalhes

async function openMovie(id) {
  try {
    state.current = await api(`/movies/${id}`);
    renderDetail();
    const dialog = $("#movie-dialog");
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
  const m = state.current;
  const box = $("#movie-detail");

  const community = h("div", { class: "community" },
    m.avg_rating != null
      ? [h("strong", {}, `★ ${m.avg_rating.toFixed(1)}`), `média de ${m.ratings_count} ${m.ratings_count === 1 ? "nota" : "notas"}`]
      : "Ainda sem notas da comunidade.");

  let personal;
  if (!state.user) {
    personal = h("div", { class: "login-cta" },
      h("span", {}, "Entre para dar sua nota e adicionar à sua lista."),
      h("button", { class: "btn primary small", type: "button", onclick: () => openAuth("login") }, "Entrar"));
  } else {
    const statusButtons = Object.entries(STATUS_LABEL).map(([value, label]) =>
      h("button", {
        class: `btn small toggle ${m.my_status === value ? "on" : ""}`, type: "button",
        "aria-pressed": m.my_status === value ? "true" : "false",
        onclick: () => setEntry(m.id, { status: value }),
      }, `${STATUS_ICON[value]} ${label}`));
    if (m.my_status) {
      statusButtons.push(h("button", { class: "btn small ghost", type: "button", onclick: () => removeEntry(m.id) }, "Remover da lista"));
    }
    personal = h("div", { style: "display:grid;gap:1rem" },
      h("div", {}, h("div", { class: "section-label" }, "Minha lista"), h("div", { class: "status-buttons", style: "margin-top:.5rem" }, statusButtons)),
      h("div", {},
        h("div", { class: "section-label" }, "Minha nota"),
        h("div", { class: "rating-row", style: "margin-top:.4rem" },
          ...starWidget(m.my_rating, (value) => setEntry(m.id, { rating: value })),
          m.my_rating != null
            ? h("button", { class: "btn small ghost", type: "button", onclick: () => setEntry(m.id, { rating: null }) }, "Limpar nota")
            : null)));
  }

  const manage = state.user
    ? h("div", { class: "manage" },
        h("button", { class: "btn small ghost", type: "button", onclick: () => openEditor(m) }, "Editar filme"),
        h("button", { class: "btn small danger", type: "button", onclick: () => deleteMovie(m) }, "Excluir do catálogo"))
    : null;

  box.replaceChildren(
    h("div", { class: "detail" },
      poster(m, { badges: false }),
      h("div", { class: "detail-body" },
        h("div", {},
          m.in_theaters ? h("span", { class: "chip", style: "color:var(--accent-2);margin-bottom:.6rem" }, "🎟 Em cartaz") : null,
          h("h2", {}, m.title),
          h("div", { class: "meta" }, `${m.year} · ${m.genre} · Direção: ${m.director}`)),
        community,
        m.synopsis ? h("p", { class: "synopsis" }, m.synopsis) : null,
        personal,
        manage))
  );
}

async function setEntry(id, body) {
  if (!state.user) { openAuth("login"); return; }
  try {
    const movie = await api(`/me/movies/${id}`, { method: "PUT", body });
    if (state.current?.id === id) { state.current = movie; renderDetail(); }
    if ("status" in body) toast(`“${movie.title}” em ${STATUS_LABEL[movie.my_status]}.`);
    else if (body.rating != null) toast(`Você deu ${body.rating}/10 para “${movie.title}”.`);
    else toast("Nota removida.");
    refresh();
  } catch (err) {
    if (err.status !== 401) toast(err.message, true);
  }
}

async function removeEntry(id) {
  try {
    const movie = await api(`/me/movies/${id}`, { method: "DELETE" });
    if (state.current?.id === id) { state.current = movie; renderDetail(); }
    toast(`“${movie.title}” saiu da sua lista.`);
    refresh();
  } catch (err) {
    if (err.status !== 401) toast(err.message, true);
  }
}

// ------------------------------------------------------------------ adicionar / editar

function openEditor(movie = null) {
  if (!state.user) { openAuth("login"); return; }
  state.editingId = movie?.id ?? null;
  $("#edit-title").textContent = movie ? "Editar filme" : "Adicionar filme";
  $("#e-title").value = movie?.title ?? "";
  $("#e-director").value = movie?.director ?? "";
  $("#e-year").value = movie?.year ?? new Date().getFullYear();
  $("#e-genre").value = movie?.genre ?? "";
  $("#e-poster").value = movie?.poster_url ?? "";
  $("#e-synopsis").value = movie?.synopsis ?? "";
  $("#e-theaters").checked = movie?.in_theaters ?? false;
  showFormError("#edit-error", "");
  $("#movie-dialog").close();
  $("#edit-dialog").showModal();
  $("#e-title").focus();
}

async function submitEditor(ev) {
  ev.preventDefault();
  const body = {
    title: $("#e-title").value,
    director: $("#e-director").value,
    year: Number($("#e-year").value),
    genre: $("#e-genre").value,
    poster_url: $("#e-poster").value,
    synopsis: $("#e-synopsis").value,
    in_theaters: $("#e-theaters").checked,
  };
  const id = state.editingId;
  try {
    const movie = await api(id ? `/movies/${id}` : "/movies", { method: id ? "PUT" : "POST", body });
    $("#edit-dialog").close();
    toast(id ? "Filme atualizado." : `“${movie.title}” adicionado ao catálogo.`);
    await refresh();
    openMovie(movie.id);
  } catch (err) {
    showFormError("#edit-error", err.message);
  }
}

async function deleteMovie(movie) {
  if (!confirm(`Excluir “${movie.title}” do catálogo? As notas e listas de todos os usuários para esse filme também serão apagadas.`)) return;
  try {
    await api(`/movies/${movie.id}`, { method: "DELETE" });
    $("#movie-dialog").close();
    toast("Filme excluído.");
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
  $("#auth-form").addEventListener("submit", submitAuth);
  $("#edit-form").addEventListener("submit", submitEditor);
  $("#add-movie").addEventListener("click", () => openEditor());
}

async function init() {
  bindDialogs();
  bindCatalogFilters();
  window.addEventListener("hashchange", refresh);
  try {
    state.user = (await api("/auth/me")).user;
  } catch {
    state.user = null;
  }
  renderAccount();
  await refresh();
}

init();
