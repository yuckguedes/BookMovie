/** Lista pessoal: marcar status (quero ver/ler, em andamento, concluído) e dar nota. */

import { api } from "../core/api.js";
import { emit } from "../core/events.js";
import { KIND } from "../core/labels.js";
import { state } from "../core/state.js";
import { toast } from "../components/toast.js";
import { openAuth } from "./auth.js";

/** Atualiza status, nota e/ou resenha. Devolve a obra atualizada (ou null se não deu certo). */
export async function setEntry(work, body) {
  if (!state.user) {
    openAuth("login", "Entre para dar sua nota e montar sua lista.");
    return null;
  }
  try {
    const updated = await api(`/me/works/${work.id}`, { method: "PUT", body });
    if ("review" in body) toast(updated.my_review ? "Resenha salva." : "Resenha apagada.");
    else if ("status" in body) toast(`“${updated.title}” em ${KIND[updated.kind].status[updated.my_status]}.`);
    else if (body.rating != null) toast(`Você deu ${body.rating}/10 para “${updated.title}”.`);
    else toast("Nota removida.");
    emit("entry", updated);
    return updated;
  } catch (err) {
    if (err.status !== 401) toast(err.message, { error: true });
    return null;
  }
}

export async function removeEntry(work) {
  try {
    const updated = await api(`/me/works/${work.id}`, { method: "DELETE" });
    toast(`“${updated.title}” saiu da sua lista.`);
    emit("entry", updated);
    return updated;
  } catch (err) {
    if (err.status !== 401) toast(err.message, { error: true });
    return null;
  }
}
