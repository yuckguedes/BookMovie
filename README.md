# BookMovie

Catálogo de **filmes e livros** com contas de usuário. Cada pessoa monta sua lista (*Quero ver / Assistindo / Assistido* para filmes, *Quero ler / Lendo / Lido* para livros) e dá notas de 1 a 10. A tela inicial mostra filmes em cartaz, lançamentos, livros e os mais bem avaliados. Um seletor no topo alterna entre *Tudo*, *Filmes* e *Livros*.

Os livros são buscados e importados do [Open Library](https://openlibrary.org), com capa, autor, ano, páginas e sinopse. Por enquanto os filmes são cadastrados manualmente; a integração com o TMDB vem depois.

Backend em Flask + SQLite; interface em HTML/CSS/JS puro servida em `/`.

## Instalação

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
flask --app app seed      # opcional: adiciona filmes de exemplo à vitrine
python app.py
```

Acesse http://127.0.0.1:5000/, crie uma conta e use **+ Adicionar → Buscar livro** no Catálogo.

O banco fica em `instance/bookmovie.db`. A chave das sessões de login é gerada em `instance/secret_key` na primeira execução. Para definir outra, use a variável de ambiente `BOOKMOVIE_SECRET_KEY`. A pasta `instance/` não vai para o git.

Bancos da versão anterior (só filmes) são migrados sozinhos na primeira execução. As tabelas antigas ficam guardadas como `legacy_movies` e `legacy_user_movies`.

A lista de filmes de exemplo em `seed.py` é estática: confira as datas e o que está em cartaz antes de usar de verdade.

## Arquivos

- `app.py`: rotas, validação e autenticação
- `models.py`: tabelas (`works`, `users`, `user_works`) e migração automática
- `openlibrary.py`: busca e importação de livros do Open Library
- `seed.py`: filmes de exemplo
- `templates/index.html`, `static/`: interface
- `tests/`: testes (o Open Library é simulado, sem acesso à internet)

## API

Erros seguem o formato `{"error": ..., "message": ...}`. Rotas marcadas com 🔒 exigem login (cookie de sessão).

Uma **obra** tem: `kind` (`movie` ou `book`), `title`, `creator` (direção ou autoria), `year`, `genre`, `synopsis`, `cover_url`, `pages` (só livros) e `in_theaters` (só filmes). Também traz `avg_rating` e `ratings_count` (notas de todos os usuários) e `my_status` e `my_rating` (do usuário logado). Os status são `want`, `in_progress` e `done`.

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
| GET | `/works` | Lista. Filtros: `kind`, `q` (título/criador), `genre`, `year`, `in_theaters=1`; 🔒 `status` ou `mine=1` (sua lista). Ordenação: `sort` (title, creator, year, rating, genre, id) e `order` (asc/desc). Paginação: `page` e `per_page` (retorna `{items, page, per_page, total}`) |
| GET | `/works/stats?kind=` | Total, quantidade por tipo e por gênero, em cartaz, nota média |
| GET | `/works/<id>` | Detalhes |
| POST 🔒 | `/works` | Adiciona (obrigatórios: kind, title, creator) |
| PUT 🔒 / PATCH 🔒 | `/works/<id>` | Substitui / atualiza parcialmente |
| DELETE 🔒 | `/works/<id>` | Remove (apaga também as notas e listas dessa obra) |

### Open Library
| Método | Rota | Descrição |
|---|---|---|
| GET | `/external/books/search?q=` | Busca livros no Open Library. Cada resultado traz `in_catalog_id` se já estiver no catálogo |
| POST 🔒 | `/works/import` | Importa um livro: `{"source": "openlibrary", "external_id": "/works/OL…W"}`. Se já existir, devolve o existente |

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

## Publicar no GitHub

Crie um repositório vazio no GitHub (sem README nem .gitignore) e rode:

```powershell
git remote add origin https://github.com/SEU-USUARIO/SEU-REPOSITORIO.git
git push -u origin main
```
