/** Cliente da API do BookMovie (/api/...). Erros viram ApiError com a mensagem do servidor. */

import { emit } from "./events.js";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export async function api(path, { method = "GET", body } = {}) {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError("Sem conexão com o servidor. Verifique a internet e tente de novo.", 0);
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/")) emit("unauthorized", data.message);
    throw new ApiError(data.message || `Erro ${response.status}`, response.status);
  }
  return data;
}

/** {kind: "movie", q: ""} -> "?kind=movie" (valores vazios ficam de fora). */
export function query(params) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === "" || value == null || value === false) continue;
    search.set(key, value === true ? "1" : value);
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}
