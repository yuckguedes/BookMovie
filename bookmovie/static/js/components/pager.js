/** Paginação com links reais (dá para abrir uma página em outra aba). */

import { h } from "../core/dom.js";

export function pager(data, hrefFor) {
  const pages = Math.max(1, Math.ceil(data.total / data.per_page));
  if (pages <= 1) return null;
  const link = (page, label, rel) =>
    page >= 1 && page <= pages
      ? h("a", { class: "btn ghost small", href: hrefFor(page), rel }, label)
      : h("span", { class: "btn ghost small", "aria-disabled": "true" }, label);
  return h("nav", { class: "pager", "aria-label": "Paginação" },
    link(data.page - 1, "‹ Anterior", "prev"),
    h("span", {}, `Página ${data.page} de ${pages}`),
    link(data.page + 1, "Próxima ›", "next"));
}
