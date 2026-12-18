# BookMovie

Catálogo de **filmes e livros** com contas de usuário. Cada pessoa monta sua lista (*Quero ver / Assistindo / Assistido* para filmes, *Quero ler / Lendo / Lido* para livros) e dá notas de 1 a 10. A tela inicial mostra filmes em cartaz, lançamentos, livros e os mais bem avaliados. Um seletor no topo alterna entre *Tudo*, *Filmes* e *Livros*.

Os filmes vêm do [TMDB](https://www.themoviedb.org), com título e sinopse em português, pôster, imagem de fundo e direção. A prateleira **Em cartaz** mostra os filmes em exibição nos cinemas do Brasil e se atualiza sozinha a cada 12 horas. Os livros vêm do [Open Library](https://openlibrary.org), com capa, autor, ano, páginas e sinopse. Também dá para cadastrar qualquer obra manualmente.

Backend em Flask + SQLite; interface em HTML/CSS/JS puro servida em `/`.

## Instalação

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Acesse http://127.0.0.1:5000/, crie uma conta e use **+ Adicionar** no Catálogo para buscar filmes e livros.

### Token do TMDB

Os filmes precisam de um token de leitura gratuito do TMDB. Crie uma conta em themoviedb.org, vá em *Configurações → API* e copie o **Token de leitura da API**. Depois crie um arquivo `.env` na pasta do projeto com esta linha:

```
TMDB_READ_TOKEN=seu_token_aqui
```

O `.env` não vai para o git. Sem o token o site funciona, mas sem busca de filmes e sem "Em cartaz" automático.

Comandos úteis:

```powershell
flask --app app sync-cinemas   # atualiza "Em cartaz" e "Em breve nos cinemas" agora
flask --app app sync-books     # atualiza "Livros em alta" agora (o Open Library pode demorar)
```

O banco fica em `instance/bookmovie.db`. A chave das sessões de login é gerada em `instance/secret_key` na primeira execução. Para definir outra, use a variável de ambiente `BOOKMOVIE_SECRET_KEY`. A pasta `instance/` não vai para o git.

Bancos da versão anterior (só filmes) são migrados sozinhos na primeira execução. As tabelas antigas ficam guardadas como `legacy_movies` e `legacy_user_movies`.

## Arquivos

- `app.py`: rotas, validação e autenticação
- `models.py`: tabelas (`works`, `users`, `user_works`) e migração automática
- `tmdb.py`: busca e importação de filmes e "Em cartaz" do TMDB
- `openlibrary.py`: busca e importação de livros do Open Library
- `templates/index.html`, `static/`: interface
- `tests/`: testes (TMDB e Open Library são simulados; os testes nunca acessam a internet)

## API

Erros seguem o formato `{"error": ..., "message": ...}`. Rotas marcadas com 🔒 exigem login (cookie de sessão).

Uma **obra** tem: `kind` (`movie` ou `book`), `title`, `creator` (direção ou autoria), `year`, `genre`, `synopsis`, `cover_url`, `backdrop_url`, `pages` e `trending_rank` (só livros: posição em "em alta"), `in_theaters`, `coming_soon` e `release_date` (só filmes: estreia no Brasil, AAAA-MM-DD). Também traz `avg_rating` e `ratings_count` (notas de todos os usuários) e `my_status` e `my_rating` (do usuário logado). Os status são `want`, `in_progress` e `done`.

### Conta
| Método | Rota | Descrição |
|---|---|---|
| POST | `/auth/register` | Cria conta e já entra (`username` 3–30 caracteres, `password` 6–128) |
| POST | `/auth/login` | Entra (`username`, `password`) |
| POST | `/auth/logout` | Sai |
| GET | `/auth/me` | Usuário atual (`{"user": null}` se não estiver logado) |

### Catálogo
| Método | Rota | Descrição |
|---|---|---|
| GET | `/works` | Lista. Filtros: `kind`, `q` (título/criador), `genre`, `year`, `in_theaters=1`, `coming_soon=1`, `released=1` (sem as estreias futuras), `trending=1`; 🔒 `status` ou `mine=1` (sua lista). Ordenação: `sort` (title, creator, year, rating, genre, id, release_date, trending_rank) e `order` (asc/desc). Paginação: `page` e `per_page` (retorna `{items, page, per_page, total}`) |
| GET | `/works/stats?kind=` | Total, quantidade por tipo e por gênero, em cartaz, nota média |
| GET | `/works/<id>` | Detalhes |
| POST 🔒 | `/works` | Adiciona (obrigatórios: kind, title, creator) |
| PUT 🔒 / PATCH 🔒 | `/works/<id>` | Substitui / atualiza parcialmente |
| DELETE 🔒 | `/works/<id>` | Remove (apaga também as notas e listas dessa obra) |

### Fontes externas (TMDB e Open Library)
| Método | Rota | Descrição |
|---|---|---|
| GET | `/config` | `tmdb_enabled` e quando os cinemas e os livros em alta foram atualizados pela última vez |
| GET | `/external/movies/search?q=` | Busca filmes no TMDB. Cada resultado traz `in_catalog_id` se já estiver no catálogo |
| GET | `/external/books/search?q=` | Busca livros no Open Library (mesmo formato) |
| POST 🔒 | `/works/import` | Importa: `{"source": "tmdb", "external_id": "693134"}` ou `{"source": "openlibrary", "external_id": "/works/OL…W"}`. Se já existir, devolve o existente. Um filme cadastrado à mão com mesmo ano e mesmo título ou diretor é completado em vez de duplicado |
| POST | `/tmdb/sync-now-playing` | Atualiza "Em cartaz" e "Em breve" se a última atualização tiver mais de 12 h. Com `{"force": true}` 🔒, atualiza na hora |
| POST | `/openlibrary/sync-trending` | Atualiza os livros em alta da semana se a última atualização tiver mais de 24 h. Com `{"force": true}` 🔒, atualiza na hora |
| GET | `/works/<id>/extras` | Filmes do TMDB: duração, elenco e trailer (guardados em memória por 24 h). Livros do Open Library sem sinopse ou gênero: completa e salva |

### Minha lista
| Método | Rota | Descrição |
|---|---|---|
| PUT 🔒 | `/me/works/<id>` | Define `status` e/ou `rating` (0–10 ou null). Dar nota sem status marca como concluído |
| DELETE 🔒 | `/me/works/<id>` | Tira a obra da sua lista |
| GET 🔒 | `/me/stats?kind=` | Contagem por status (geral e por tipo), quantas você avaliou, sua nota média |

## Testes

```powershell
pip install -r requirements-dev.txt
python -m pytest -q
```

## Créditos

Dados de filmes: [TMDB](https://www.themoviedb.org). Este produto usa a API do TMDB, mas não é endossado nem certificado pelo TMDB. Dados de livros: [Open Library](https://openlibrary.org).
