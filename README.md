# GeFilmes

Catálogo de filmes com contas de usuário: cada pessoa monta sua lista (Quero ver / Assistindo / Assistido) e dá notas de 1 a 10. A tela inicial mostra os filmes em cartaz, os lançamentos recentes e os mais bem avaliados.

Backend em Flask + SQLite; interface em HTML/CSS/JS puro servida em `/`.

## Instalação

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
flask --app app seed      # opcional: adiciona filmes de exemplo à vitrine
python app.py
```

Acesse http://127.0.0.1:5000/.

O banco fica em `instance/movies.db`. A chave das sessões de login é gerada em `instance/secret_key` na primeira execução. Para definir outra, use a variável de ambiente `GEFILMES_SECRET_KEY`.

A lista de exemplo em `seed.py` é estática: confira as datas e o que está em cartaz antes de usar de verdade.

## Arquivos

- `app.py`: rotas, validação e autenticação
- `models.py`: tabelas (`movies`, `users`, `user_movies`) e migração automática de bancos antigos
- `seed.py`: filmes de exemplo
- `templates/index.html`, `static/`: interface

## API

Erros seguem o formato `{"error": ..., "message": ...}`. Rotas marcadas com 🔒 exigem login (cookie de sessão).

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
| GET | `/movies` | Lista. Filtros: `q` (título/diretor), `genre`, `year`, `in_theaters=1`; 🔒 `status` ou `mine=1` (sua lista). Ordenação: `sort` (title, director, year, rating, genre, id) e `order` (asc/desc). Paginação: `page` e `per_page` (retorna `{items, page, per_page, total}`) |
| GET | `/movies/stats` | Total, em cartaz, filmes por gênero, nota média geral |
| GET | `/movies/<id>` | Detalhes |
| POST 🔒 | `/movies` | Adiciona (obrigatórios: title, director, year, genre; opcionais: synopsis, poster_url, in_theaters) |
| PUT 🔒 / PATCH 🔒 | `/movies/<id>` | Substitui / atualiza parcialmente |
| DELETE 🔒 | `/movies/<id>` | Remove (apaga também as notas e listas desse filme) |

Cada filme retorna também `avg_rating` e `ratings_count` (notas de todos os usuários) e `my_status` e `my_rating` (do usuário logado).

### Minha lista
| Método | Rota | Descrição |
|---|---|---|
| PUT 🔒 | `/me/movies/<id>` | Define `status` (plan_to_watch, watching, watched) e/ou `rating` (0–10 ou null). Dar nota sem status marca como assistido |
| DELETE 🔒 | `/me/movies/<id>` | Tira o filme da sua lista |
| GET 🔒 | `/me/stats` | Contagem por status, quantos você avaliou, sua nota média |

## Testes

```powershell
pip install -r requirements-dev.txt
python -m pytest -q
```
