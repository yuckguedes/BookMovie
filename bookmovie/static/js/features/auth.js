/** Conta: menu do usuário no topo, janela de entrar/criar conta e sair. */

import { api } from "../core/api.js";
import { $, $$, h } from "../core/dom.js";
import { on } from "../core/events.js";
import { setUser, state } from "../core/state.js";
import { toast } from "../components/toast.js";

const DEFAULT_HINT = "Entre para dar notas e montar sua lista.";
let mode = "login";

function renderAccount() {
  const box = $("#account");
  if (!box) return;
  if (!state.user) {
    box.replaceChildren(h("button", { class: "btn primary", type: "button", onclick: () => openAuth("login") }, "Entrar"));
    return;
  }
  const name = state.user.username;
  const menu = h("details", { class: "user-menu" },
    h("summary", { "aria-label": `Conta de ${name}` }, h("span", { class: "avatar", "aria-hidden": "true" }, name[0].toUpperCase()), h("span", { class: "user-name" }, name)),
    h("div", { class: "menu" },
      h("a", { href: `/perfil/${encodeURIComponent(name)}` }, "Meu perfil"),
      h("a", { href: "/minha-lista" }, "Minha lista"),
      h("button", { type: "button", onclick: logout }, "Sair")));
  menu.addEventListener("click", (ev) => {
    if (ev.target.closest(".menu")) menu.open = false;
  });
  box.replaceChildren(menu);
}

function setMode(next) {
  mode = next;
  for (const tab of $$("#auth-dialog .tab")) {
    const active = tab.dataset.mode === mode;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", active ? "true" : "false");
  }
  $("#auth-submit").textContent = mode === "login" ? "Entrar" : "Criar conta";
  $("#auth-password").autocomplete = mode === "login" ? "current-password" : "new-password";
}

function showError(message) {
  const el = $("#auth-error");
  el.textContent = message || "";
  el.hidden = !message;
}

/** Abre a janela de login. `message` explica por que (ex.: "Entre para adicionar ao catálogo."). */
export function openAuth(nextMode = "login", message) {
  setMode(nextMode);
  $("#auth-form").reset();
  showError("");
  $("#auth-hint").textContent = message || DEFAULT_HINT;
  const dialog = $("#auth-dialog");
  if (!dialog.open) dialog.showModal();
  $("#auth-username").focus();
}

async function submit(ev) {
  ev.preventDefault();
  const button = $("#auth-submit");
  const body = { username: $("#auth-username").value.trim(), password: $("#auth-password").value };
  button.disabled = true;
  try {
    const data = await api(mode === "login" ? "/auth/login" : "/auth/register", { method: "POST", body });
    $("#auth-dialog").close();
    toast(mode === "login" ? `Bem-vindo de volta, ${data.user.username}!` : `Conta criada. Olá, ${data.user.username}!`);
    setUser(data.user);
  } catch (err) {
    showError(err.message);
  } finally {
    button.disabled = false;
  }
}

async function logout() {
  await api("/auth/logout", { method: "POST" }).catch(() => {});
  toast("Você saiu da sua conta.");
  setUser(null);
}

export function initAuth() {
  for (const tab of $$("#auth-dialog .tab")) {
    tab.addEventListener("click", () => {
      setMode(tab.dataset.mode);
      showError("");
    });
  }
  $("#auth-form").addEventListener("submit", submit);
  on("auth", renderAccount);
  on("unauthorized", (message) => {
    setUser(null);
    openAuth("login", message);
  });
  renderAccount();
}
