/**
 * Navegação sem recarregar a página (History API). Os endereços são reais
 * (/catalogo, /obra/12…): abrir um link em outra aba ou recarregar também funciona,
 * porque o servidor entrega a mesma página para todos eles.
 */

import { emit } from "./events.js";

const routes = [];
let current = { cleanup: null, token: 0 };

/** Registra uma página: route("work", /^\/obra\/(?<id>\d+)$/, renderFn). */
export function route(name, pattern, view) {
  routes.push({ name, pattern, view });
}

export function match(pathname) {
  for (const r of routes) {
    const m = r.pattern.exec(pathname);
    if (m) return { name: r.name, view: r.view, params: m.groups || {} };
  }
  return null;
}

const scrollToY = (y) => window.scrollTo({ top: y, behavior: "instant" });

function saveScroll() {
  history.replaceState({ ...history.state, scrollY: window.scrollY }, "");
}

/**
 * Vai para `url`. replace=true troca o endereço atual sem criar entrada no histórico
 * (usado nos filtros); keepScroll mantém a posição da página.
 */
export function navigate(url, { replace = false, keepScroll = false } = {}) {
  const target = new URL(url, location.href);
  if (target.origin !== location.origin || !match(target.pathname)) {
    location.assign(target.href);
    return;
  }
  const same = target.href === location.href;
  saveScroll();
  if (replace || same) history.replaceState({ ...history.state, scrollY: 0 }, "", target);
  else history.pushState({ inApp: true, scrollY: 0 }, "", target);
  if (!keepScroll) scrollToY(0);
  render({ focus: !keepScroll });
}

/** Atualiza o endereço sem desenhar a página de novo (ex.: corrigir parâmetros). */
export function replaceUrl(url) {
  history.replaceState(history.state, "", new URL(url, location.href));
}

/** Há uma página anterior deste site no histórico (para o botão "Voltar"). */
export const canGoBack = () => Boolean(history.state?.inApp);

/** Desenha a página do endereço atual. Cada página recebe um contexto para saber se ainda é a atual. */
export async function render({ focus = false, restoreScroll = false, soft = false } = {}) {
  const found = match(location.pathname);
  if (!found) {
    location.reload();
    return;
  }
  current.cleanup?.();
  current.cleanup = null;
  const token = ++current.token;
  const ctx = {
    name: found.name,
    params: found.params,
    query: new URLSearchParams(location.search),
    soft, // redesenho por mudança de dados: mantém o conteúdo na tela até os novos dados chegarem
    isCurrent: () => token === current.token,
    onLeave: (fn) => {
      if (token === current.token) current.cleanup = fn;
    },
  };
  emit("route", ctx);
  try {
    await found.view(ctx);
  } finally {
    if (ctx.isCurrent()) {
      if (restoreScroll) scrollToY(history.state?.scrollY || 0);
      if (focus) document.getElementById("app")?.focus({ preventScroll: true });
    }
  }
}

/** Liga os links internos e o botão voltar do navegador. */
export function startRouter() {
  history.scrollRestoration = "manual";
  document.addEventListener("click", (ev) => {
    if (ev.defaultPrevented || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
    const link = ev.target.closest("a[href]");
    if (!link || link.target || link.hasAttribute("download") || link.origin !== location.origin) return;
    if (!match(link.pathname)) return;
    ev.preventDefault();
    navigate(link.href);
  });
  window.addEventListener("popstate", () => render({ restoreScroll: true }));
}
