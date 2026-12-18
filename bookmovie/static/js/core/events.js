/**
 * Avisos entre as partes da interface, sem que uma importe a outra.
 *  - "auth": entrou ou saiu da conta
 *  - "kind": mudou o seletor Tudo / Filmes / Livros
 *  - "entry": status ou nota de uma obra mudou (detalhe: a obra atualizada)
 *  - "catalog": o catálogo mudou (obra criada, editada, excluída ou listas atualizadas)
 *  - "unauthorized": a API pediu login (detalhe: mensagem)
 */
const listeners = new Map();

export function on(event, fn) {
  if (!listeners.has(event)) listeners.set(event, new Set());
  listeners.get(event).add(fn);
  return () => listeners.get(event).delete(fn);
}

export function emit(event, detail) {
  for (const fn of [...(listeners.get(event) || [])]) fn(detail);
}
