/** Comportamento comum das janelas (diálogos) e a confirmação estilizada. */

import { $, $$ } from "../core/dom.js";

export function initDialogs() {
  for (const dialog of $$("dialog")) {
    dialog.addEventListener("click", (ev) => {
      if (ev.target.closest("[data-close]")) {
        dialog.close();
        return;
      }
      if (ev.target !== dialog) return;
      // Clique no fundo escuro, fora da caixa, fecha a janela
      const r = dialog.getBoundingClientRect();
      const outside = ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom;
      if (outside) dialog.close();
    });
  }
}

/** Pergunta de confirmação. Resolve true se a pessoa confirmar. */
export function confirmDialog({ title, message, confirmLabel = "Confirmar" }) {
  const dialog = $("#confirm-dialog");
  $("#confirm-title").textContent = title;
  $("#confirm-message").textContent = message;
  $("#confirm-ok").textContent = confirmLabel;
  dialog.returnValue = "";
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "ok"), { once: true });
  });
}
