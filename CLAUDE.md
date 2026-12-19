# CLAUDE.md

Guia do projeto **BookMovie** para quem (pessoa ou IA) for trabalhar no código.
O README explica como usar; este arquivo explica como o código está organizado e as regras a seguir.

## O que é

Site pessoal para catalogar **filmes e livros** (parecido com Letterboxd/Filmow + Skoob/Goodreads):
contas de usuário, lista por status (quero / em andamento / concluído) e notas de 0 a 10.
Filmes vêm do TMDB, livros do Open Library; também dá para cadastrar à mão.

- Idioma: **português do Brasil** em tudo que o usuário vê (telas, mensagens de erro, commits, docs).
  Nomes de código (variáveis, funções, campos da API) ficam em inglês.
- Repositório privado no GitHub (`yuckguedes/BookMovie`), branch `main`.

## Stack

- Python 3.13 (código compatível com 3.11+), Flask 3.1, Flask-SQLAlchemy 3.1 (SQLAlchemy 2.x tipado:
  `Mapped`/`mapped_column`), Flask-Migrate (Alembic), SQLite em `instance/bookmovie.db`.
- Frontend: HTML (Jinja) + CSS + **JavaScript puro em módulos ES, sem build, sem framework, sem npm**.
- Ferramentas: pytest, ruff (lint + formatação). Configuração em `pyproject.toml`.

## Comandos

Ambiente virtual em `.venv` (Windows). Rode a partir da raiz do projeto:

```powershell
.venv\Scripts\flask db upgrade          # cria/atualiza o banco
.venv\Scripts\flask run --debug         # servidor em http://127.0.0.1:5000/
.venv\Scripts\python -m pytest          # testes (todos devem passar)
.venv\Scripts\ruff check .              # lint
.venv\Scripts\ruff format .             # formatação (linha de até 120 caracteres)
docker compose up --build               # imagem de produção em http://localhost:8000/ (gunicorn)
.venv\Scripts\flask sync-cinemas        # atualiza "Em cartaz"/"Em breve" (TMDB)
.venv\Scripts\flask sync-books          # atualiza "Livros em alta" (Open Library)
```

`.flaskenv` define `FLASK_APP=bookmovie`; o `flask` carrega `.env` sozinho (python-dotenv).
Em Git Bash, para caminhos de SQLite use `$(pwd -W)` (`C:/...`), nunca `/c/...`.

## Estrutura

```
bookmovie/
  __init__.py      create_app(test_config=None): configuração, extensões, blueprints, erros, segurança, CLI
  config.py        Config padrão; load_secret_key() gera instance/secret_key
  extensions.py    db, migrate, convenção de nomes de constraints, PRAGMA foreign_keys=ON no SQLite
  models.py        Work, User, UserWork, AppState (+ KINDS, STATUSES, SOURCES)
  auth.py          current_user(), login_user(), logout_user(), @login_required; a sessão guarda o id e uma
                   marca do hash da senha (id sozinho não basta: o banco do Render recomeça e reusa ids)
  security.py      CSP e demais cabeçalhos; bloqueia POST/PUT/PATCH/DELETE com Origin de outro site (403)
  errors.py        ValidationError (400), ExternalServiceError (502), IntegrationDisabled (503);
                   JSON {error, message} em /api, página HTML no resto
  cli.py           comandos sync-cinemas e sync-books
  pages.py         páginas: /, /catalogo, /minha-lista, /obra/<id>, /perfil/<nome> (todas renderizam app.html)
  api/             blueprint "api" (/api) com auth, works, me, sources, health; helpers.py lê corpo/args
  services/        regras de negócio (validation, queries, works, entries, accounts, external, sync,
                   ratelimit = limite de tentativas em memória, health)
  integrations/    http.py (get_json com nova tentativa), cache.py (TTLCache), tmdb.py, openlibrary.py
  templates/       base.html, app.html, partials/ (topbar, footer, dialogs), errors/error.html
  static/          css/main.css, img/favicon.svg, js/
migrations/        Alembic; versions/ com as migrações
tests/             pytest
docs/screenshots/  imagens do README (tiradas com dados de uma conta de demonstração, apagada depois)
wsgi.py            entrada para servidor de produção (carrega .env)
Dockerfile         python:3.13-slim + gunicorn (1 worker, 8 threads); roda `flask db upgrade` ao iniciar
.github/workflows/ testes.yml: ruff + pytest + build e /api/health da imagem Docker
render.yaml        Blueprint do Render (Docker, plano grátis, região ohio); disco efêmero = SQLite zera ao reiniciar
```

### Camadas (respeitar)

`pages.py` / `api/*` → `services/*` → `models.py` e `integrations/*`

- Rotas só leem o pedido (via `api/helpers.py`), chamam um serviço e devolvem `jsonify`/template.
  Nada de regra de negócio nem consulta SQL complexa nas rotas.
- Serviços levantam exceções de `errors.py` (ou `werkzeug.exceptions`) em vez de montar respostas.
- Integrações não conhecem o banco nem o Flask além de `current_app.config`; devolvem dicts normalizados.
- `services/external.py` e `services/sync.py` chamam as integrações **pelo módulo**
  (`tmdb.now_playing()`, não `from ... import now_playing`) para os testes poderem simular com monkeypatch.

### Domínio

- `Work.kind`: `movie` ou `book`. `creator` = direção (filme) ou autoria (livro).
  Só livros têm `pages`/`trending_rank`; só filmes têm `in_theaters`/`coming_soon`/`release_date`
  (aplicado em `services/works.apply_kind_rules`).
- Status internos: `want`, `in_progress`, `done`; os rótulos mudam por tipo
  (Quero ver/Assistindo/Assistido × Quero ler/Lendo/Lido) e ficam em `static/js/core/labels.js`.
- Notas e resenhas são por usuário (`UserWork.rating`, `review`, `reviewed_at`). Dar nota ou escrever resenha
  sem status marca como `done`. Tirar da lista apaga a resenha junto.
- `UserWork.completed_at`: preenchido ao virar `done`, apagado ao sair de `done` (`services/entries.py`).
  É a base da retrospectiva do ano (`services/profiles.py`), que conta no horário de Brasília (UTC-3).
- Perfis são públicos (`/perfil/<nome>`, `/api/users/<nome>`): notas, resenhas e concluídos; "quero" só em número.
- `source` + `external_id` é único: importar de novo devolve a obra existente.
- `AppState` guarda quando as listas automáticas foram sincronizadas (12 h cinemas, 24 h livros).

## Frontend (bookmovie/static/js)

- `main.js` registra as rotas e liga o topo. Pastas: `core/` (dom, api, router, state, events,
  labels, format), `components/` (cards, hero, stars, pager, toast), `features/` (auth, editor,
  dialogs, entries, reviews, sync), `views/` (home, catalog, list, work, profile).
- Roteador com History API: links internos são interceptados; filtros vivem na URL em português
  (`tipo`, `busca`, `genero`, `ano`, `mostrar`, `ordem`, `pagina`, `status`).
- Dados iniciais vêm do servidor em `<script id="boot-data" type="application/json">`.
- Comunicação entre partes por eventos (`core/events.js`): `auth`, `kind`, `entry`, `catalog`,
  `unauthorized`, `route`. Re-render "suave" (`render({ soft: true })`) mantém a tela até os dados chegarem.

Regras importantes:
- **Nunca usar `innerHTML`**: crie elementos com `h(tag, props, ...filhos)` de `core/dom.js`
  (ignora `null`/`false`). Atenção: `el.replaceChildren(null)` e `el.append(null)` escrevem "null"
  na tela — use `...(x ? [x] : [])`.
- **CSP sem `unsafe-inline`**: nada de `<script>` inline nem atributo `style="..."` nos templates.
  Estilos dinâmicos só via JS (`el.style.backgroundImage = ...`). Novos domínios de imagem/iframe
  exigem ajuste em `security.py`.
- Grades CSS com fileiras roláveis precisam de `grid-template-columns: minmax(0, 1fr)`,
  senão a página ganha rolagem lateral.
- Pontos de quebra do CSS: 1100px, 760px e 520px; testar também em 375px (celular).
- Acessibilidade: botões com `aria-pressed`/`aria-checked`, rótulos escondidos com `clip-path`
  (não `display:none`) quando o texto vira só ícone.

## Banco e migrações

- Mudou `models.py`? Gere a migração: `flask db migrate -m "descrição"`, **revise** o arquivo em
  `migrations/versions/`, rode `flask db upgrade`. `render_as_batch=True` já está ligado (SQLite).
  Colunas novas `NOT NULL` precisam de `server_default`.
- O teste `tests/test_migrations.py` falha se as migrações não baterem com os modelos.
- **Antes de mexer no banco real** (`instance/bookmovie.db`), faça um backup em
  `instance/bookmovie-backup-<motivo>.db`. Há backups antigos lá; não apague.

## Testes

- `tests/conftest.py`: banco SQLite em memória (`StaticPool`) + `db.create_all()`; fixtures
  `app`, `client`, `register`, `logged_in`, `make_work`.
- **Os testes nunca acessam a internet**: `fetch_json` do TMDB e do Open Library é bloqueado
  automaticamente; simule com `monkeypatch.setattr(tmdb, "fetch_json", ...)` ou nas funções de alto nível.
- Datas futuras nos testes devem ser relativas ao ano atual (veja `FUTURE` em `test_tmdb.py`).
- Toda mudança de comportamento ganha teste. Antes de commitar: pytest, `ruff check .` e
  `ruff format --check .` limpos.

## Segredos e privacidade

- O token do TMDB fica **só** em `.env` (`TMDB_READ_TOKEN=...`), que está no `.gitignore`.
  Nunca leia, imprima, copie ou commite esse valor. `instance/` (banco e `secret_key`) também nunca vai para o git.
- Conta/dados de teste criados durante verificações no navegador devem ser apagados depois.
- Produção: `BOOKMOVIE_SECRET_KEY`, `BOOKMOVIE_SESSION_COOKIE_SECURE=true` e `BOOKMOVIE_TRUSTED_PROXIES=1`
  atrás do proxy da hospedagem (com 0, X-Forwarded-* é ignorado). O limite de login fica na memória:
  mantenha **um** processo (várias threads) ou troque por Redis.
- `.dockerignore` deixa `.env`, `instance/`, `.venv`, `tests/` e `docs/` fora da imagem.

## APIs externas

- TMDB: token de leitura (Bearer), idioma `pt-BR`, região `BR`; exige o crédito do TMDB no rodapé.
- Open Library: sem chave, **lento** (10–40 s às vezes) — mantenha tempos de espera generosos,
  nova tentativa e fallback (capa em gradiente quando a imagem não carrega).

## Fluxo de trabalho

- Mensagens de commit em português, no estilo "Verbo + o que mudou" (ex.: "Reestrutura o projeto…").
- Cada etapa concluída é commitada e enviada para `origin main`.
- Ao mudar rotas, comandos ou estrutura, atualize o README e este arquivo.
