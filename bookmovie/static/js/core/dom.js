/** Utilitários de DOM. Todo texto entra como nó de texto: nada de innerHTML. */

export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

/**
 * Cria um elemento: h("a", { href: "/", class: "logo", onclick: fn }, "texto", outroElemento).
 * Propriedades null/false são ignoradas; "on…" vira addEventListener; "style" aceita texto CSS
 * (aplicado via CSSOM, permitido pela política de segurança da página).
 */
export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value == null || value === false) continue;
    if (key === "class") el.className = value;
    else if (key === "style") el.style.cssText = value;
    else if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  appendAll(el, children);
  return el;
}

export function appendAll(el, children) {
  for (const child of children.flat(Infinity)) {
    if (child == null || child === false || child === "") continue;
    el.append(child instanceof Node ? child : String(child));
  }
  return el;
}

/** Espera `ms` sem disparar nada a cada tecla (ex.: campo de ano no catálogo). */
export function debounce(fn, ms) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

/** Título da aba do navegador: "Duna (2021) · BookMovie". */
export function setTitle(text) {
  document.title = text ? `${text} · BookMovie` : "BookMovie";
}
