/** Nota de 1 a 10 com cinco estrelas (cada meia estrela vale 1 ponto). Mouse, toque e teclado. */

import { h } from "../core/dom.js";

export function starRating(rating, onPick) {
  const pct = (value) => `${(value ?? 0) * 10}%`;
  const fill = h("span", { class: "fill" }, "★★★★★");
  fill.style.width = pct(rating);
  const label = h("span", { class: "rating-value" }, rating != null ? `${rating}/10` : "—");
  const reset = () => {
    fill.style.width = pct(rating);
    label.textContent = rating != null ? `${rating}/10` : "—";
  };
  const valueAt = (ev) => {
    const rect = stars.getBoundingClientRect();
    return Math.min(10, Math.max(1, Math.ceil(((ev.clientX - rect.left) / rect.width) * 10)));
  };
  const stars = h("span", {
    class: "stars", role: "slider", tabindex: "0",
    "aria-label": "Sua nota", "aria-valuemin": "1", "aria-valuemax": "10",
    "aria-valuenow": rating ?? 0, "aria-valuetext": rating != null ? `${rating} de 10` : "Sem nota",
    onmousemove: (ev) => {
      const value = valueAt(ev);
      fill.style.width = pct(value);
      label.textContent = `${value}/10`;
    },
    onmouseleave: reset,
    onclick: (ev) => onPick(valueAt(ev)),
    onkeydown: (ev) => {
      const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[ev.key];
      if (!step) return;
      ev.preventDefault();
      onPick(Math.min(10, Math.max(1, Math.round(rating ?? 0) + step)));
    },
  }, h("span", { class: "bg" }, "★★★★★"), fill);
  return [stars, label];
}
