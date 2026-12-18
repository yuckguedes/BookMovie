/** Textos da interface e o vocabulário das URLs (em português) traduzido para a API. */

export const KIND = {
  movie: {
    icon: "🎬", one: "Filme", many: "Filmes", creator: "Direção", slug: "filme",
    status: { want: "Quero ver", in_progress: "Assistindo", done: "Assistido" },
    doneStat: "filmes vistos",
  },
  book: {
    icon: "📖", one: "Livro", many: "Livros", creator: "Autoria", slug: "livro",
    status: { want: "Quero ler", in_progress: "Lendo", done: "Lido" },
    doneStat: "livros lidos",
  },
};

export const STATUSES = ["want", "in_progress", "done"];
export const STATUS_ICON = { want: "🔖", in_progress: "▶", done: "✓" };
const GENERIC_STATUS = { want: "Na lista", in_progress: "Em andamento", done: "Concluídos" };

export const statusLabel = (kind, status) => (kind ? KIND[kind].status[status] : GENERIC_STATUS[status]);

/** ?tipo=filme|livro */
export const KIND_BY_SLUG = { filme: "movie", livro: "book" };

/** ?ordem=… -> ordenação da API */
export const SORTS = {
  adicionados: { sort: "id", order: "desc", label: "Adicionados recentemente" },
  "mais-novos": { sort: "year", order: "desc", label: "Mais recentes" },
  "mais-antigos": { sort: "year", order: "asc", label: "Mais antigos" },
  "melhor-avaliados": { sort: "rating", order: "desc", label: "Melhor avaliados" },
  titulo: { sort: "title", order: "asc", label: "Título (A–Z)" },
  estreia: { sort: "release_date", order: "asc", label: "Data de estreia" },
  "em-alta": { sort: "trending_rank", order: "asc", label: "Mais em alta" },
};
export const DEFAULT_SORT = "adicionados";

/** ?mostrar=… -> listas automáticas (e para quais tipos fazem sentido) */
export const SHOWS = {
  "em-cartaz": { param: "in_theaters", label: "Em cartaz", kinds: ["", "movie"], sort: "mais-novos" },
  "em-breve": { param: "coming_soon", label: "Em breve nos cinemas", kinds: ["", "movie"], sort: "estreia" },
  "em-alta": { param: "trending", label: "Livros em alta", kinds: ["", "book"], sort: "em-alta" },
};

/** Minha lista: ?status=… */
export const STATUS_BY_SLUG = { quero: "want", "em-andamento": "in_progress", concluidos: "done" };
export const SLUG_BY_STATUS = Object.fromEntries(Object.entries(STATUS_BY_SLUG).map(([slug, s]) => [s, slug]));

export const SOURCES = {
  openlibrary: { name: "Open Library", url: (id) => `https://openlibrary.org${id}` },
  tmdb: { name: "TMDB", url: (id) => `https://www.themoviedb.org/movie/${id}` },
};
