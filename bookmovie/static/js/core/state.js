/** Estado global da interface: quem está logado, configuração e o tipo selecionado. */

import { emit } from "./events.js";

const KIND_KEY = "bookmovie.kind";
const KINDS = ["", "movie", "book"];

/** Dados que o servidor já colocou na página (evita requisições na abertura). */
function readBoot() {
  try {
    return JSON.parse(document.getElementById("boot-data")?.textContent || "{}");
  } catch {
    return {};
  }
}

function storedKind() {
  try {
    const kind = localStorage.getItem(KIND_KEY) || "";
    return KINDS.includes(kind) ? kind : "";
  } catch {
    return ""; // navegação privada pode bloquear o localStorage
  }
}

const boot = readBoot();

export const state = {
  user: boot.user ?? null,
  config: boot.config ?? { tmdb_enabled: false, now_playing_synced_at: null, trending_books_synced_at: null },
  kind: storedKind(),
  /** Obra entregue pelo servidor junto com a página /obra/<id> (usada só na primeira exibição). */
  bootWork: boot.work ?? null,
};

export function setUser(user) {
  if (user?.id === state.user?.id) return;
  state.user = user;
  emit("auth", user);
}

/** Troca o tipo selecionado. rerender=false só atualiza o seletor (a página já está certa). */
export function setKind(kind, { rerender = true } = {}) {
  if (!KINDS.includes(kind) || kind === state.kind) return;
  state.kind = kind;
  try {
    localStorage.setItem(KIND_KEY, kind);
  } catch {
    /* sem localStorage: vale só nesta visita */
  }
  emit("kind", { kind, rerender });
}

/** Usa (uma única vez) a obra que veio na página, se for a pedida. */
export function takeBootWork(id) {
  const work = state.bootWork;
  state.bootWork = null;
  return work && work.id === id ? work : null;
}
