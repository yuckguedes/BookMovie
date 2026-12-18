/**
 * Listas automáticas ("Em cartaz", "Em breve" e "Livros em alta"): quando estão velhas,
 * pede ao servidor para atualizá-las. No máximo uma tentativa por visita.
 */

import { api } from "../core/api.js";
import { emit } from "../core/events.js";
import { state } from "../core/state.js";
import { toast } from "../components/toast.js";

const LISTS = [
  {
    key: "now_playing_synced_at",
    maxHours: 12,
    path: "/sync/cinemas",
    enabled: () => state.config.tmdb_enabled,
    message: (r) => `Cinemas atualizados: ${r.count} em cartaz e ${r.coming_soon} estreias em breve.`,
  },
  {
    key: "trending_books_synced_at",
    maxHours: 24,
    path: "/sync/trending-books",
    enabled: () => true,
    message: (r) => `Livros em alta atualizados: ${r.count} livros.`,
  },
];
const tried = new Set();

async function syncIfStale(list) {
  if (!list.enabled() || tried.has(list.key)) return;
  const last = state.config[list.key] ? Date.parse(state.config[list.key]) : 0;
  if (Date.now() - last < list.maxHours * 3600 * 1000) return;
  tried.add(list.key);
  try {
    const result = await api(list.path, { method: "POST", body: {} });
    if (result.synced_at) state.config[list.key] = result.synced_at;
    if (result.updated) {
      toast(list.message(result));
      emit("catalog");
    }
  } catch {
    /* sem internet ou fonte fora do ar: a tela segue com o que já tem */
  }
}

export function syncStaleLists() {
  for (const list of LISTS) syncIfStale(list);
}
