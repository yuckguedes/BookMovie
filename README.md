# BookMovie

[![Testes](https://github.com/yuckguedes/BookMovie/actions/workflows/testes.yml/badge.svg)](https://github.com/yuckguedes/BookMovie/actions/workflows/testes.yml)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Flask 3.1](https://img.shields.io/badge/Flask-3.1-000000?logo=flask)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-pronto-2496ED?logo=docker&logoColor=white)

Catálogo de **filmes e livros** com contas de usuário. Cada pessoa monta sua lista (*Quero ver / Assistindo / Assistido* para filmes, *Quero ler / Lendo / Lido* para livros) dá notas de 1 a 10 e escreve resenhas. Cada usuário tem um **perfil público** com favoritos, resenhas e uma **retrospectiva do ano** (o que viu e leu mês a mês, gêneros favoritos, páginas lidas e melhores notas). A tela inicial mostra um destaque rotativo, os filmes em cartaz e as próximas estreias nos cinemas do Brasil, os livros em alta da semana, lançamentos e os mais bem avaliados. Um seletor no topo alterna entre *Tudo*, *Filmes* e *Livros*.

Os filmes vêm do [TMDB](https://www.themoviedb.org), com título e sinopse em português, pôster, imagem de fundo, direção, duração, elenco e trailer. Os livros vêm do [Open Library](https://openlibrary.org), com capa, autoria, ano, páginas e sinopse. Também dá para cadastrar qualquer obra manualmente.

Feito com Flask (fábrica de aplicação, blueprints, Flask-SQLAlchemy e Flask-Migrate) e SQLite. A interface é HTML, CSS e JavaScript puro em módulos, sem etapa de build.

**[Ver o site no ar →](https://bookmovie-zzu3.onrender.com)** (hospedado no plano grátis do Render: a primeira visita depois de um tempo parado leva uns 30 segundos)

![Tela inicial com destaque rotativo e filmes em cartaz](docs/screenshots/inicio.jpg)

| Página de uma obra | Perfil e retrospectiva do ano |
|---|---|
| ![Página do filme com nota e status](docs/screenshots/obra.jpg) | ![Perfil com a retrospectiva do ano](docs/screenshots/perfil.jpg) |

| Minha lista | No celular |
|---|---|
| ![Minha lista com estatísticas](docs/screenshots/minha-lista.jpg) | ![Página do filme no celular](docs/screenshots/celular.jpg) |

## Destaques técnicos

- **Arquitetura em camadas:** rotas finas (`pages.py`, `api/`) → regras em `services/` → banco (`models.py`) e APIs externas (`integrations/`).
- **Integrações resilientes:** TMDB e Open Library com nova tentativa, cache em memória e tempo de espera; listas "Em cartaz", "Em breve" e "Livros em alta" atualizadas sozinhas.
- **Segurança:** senhas com hash, Content-Security-Policy sem `unsafe-inline`, bloqueio de envios vindos de outros sites, limite de tentativas de login (429 com `Retry-After`), cookies seguros e HSTS em HTTPS.
- **Qualidade:** mais de 120 testes com pytest (sem acesso à internet), lint e formatação com ruff, e GitHub Actions rodando tudo a cada envio, inclusive a imagem Docker.
- **Frontend sem build:** JavaScript em módulos ES com roteador próprio (History API), URLs compartilháveis e layout responsivo.
- **Banco versionado** com Flask-Migrate (Alembic).

## Como rodar

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
flask db upgrade
flask run --debug
```

Acesse http://127.0.0.1:5000/, crie uma conta e use **+ Adicionar** no Catálogo para buscar filmes e livros.

- O arquivo `.flaskenv` já diz ao comando `flask` onde está o app (`FLASK_APP=bookmovie`).
- `flask db upgrade` cria o banco em `instance/bookmovie.db` ou o atualiza para a versão mais nova. Rode de novo sempre que atualizar o código.
- A chave das sessões de login é gerada em `instance/secret_key` na primeira execução. A pasta `instance/` não vai para o git.

### Token do TMDB

Os filmes precisam de um token de leitura gratuito do TMDB. Crie uma conta em themoviedb.org, vá em *Configurações → API* e copie o **Token de leitura da API**. Depois crie um arquivo `.env` na pasta do projeto com esta linha:

```
TMDB_READ_TOKEN=seu_token_aqui
```

O comando `flask` lê o `.env` sozinho, e o `.env` não vai para o git. Sem o token o site funciona, mas sem filmes do TMDB.

### Comandos

```powershell
flask sync-cinemas    # atualiza "Em cartaz" e "Em breve nos cinemas" agora (o site também faz isso a cada 12 h)
flask sync-books      # atualiza "Livros em alta" agora (a cada 24 h pelo site; o Open Library pode demorar)
flask db migrate -m "o que mudou"   # depois de mudar bookmovie/models.py, gera uma nova migração
```

### Configuração e produção

Qualquer configuração do Flask pode vir de uma variável de ambiente com o prefixo `BOOKMOVIE_`. As principais para publicar:

| Variável | Para quê |
|---|---|
| `TMDB_READ_TOKEN` | Token de leitura do TMDB (filmes) |
| `BOOKMOVIE_SECRET_KEY` | Chave das sessões. Sem ela, uma é gerada em `instance/secret_key` |
| `BOOKMOVIE_SESSION_COOKIE_SECURE=true` | Cookie de login só por HTTPS |
| `BOOKMOVIE_TRUSTED_PROXIES=1` | Atrás do proxy da hospedagem: usa o IP real do visitante e detecta HTTPS (liga o HSTS) |
| `BOOKMOVIE_SQLALCHEMY_DATABASE_URI` | Outro banco (padrão: SQLite em `instance/bookmovie.db`) |

O login aceita 5 senhas erradas por usuário e conexão (20 por conexão) a cada 15 minutos; depois responde 429. A contagem fica na memória do processo, por isso o servidor roda com um único processo e várias threads.

`GET /api/health` responde `{"status": "ok"}` quando o app e o banco estão funcionando.

#### Com Docker

```powershell
docker compose up --build
```

Sobe o site em http://localhost:8000/ com gunicorn. O banco fica no volume `bookmovie-data` e as migrações rodam a cada início. O token do TMDB é lido do `.env`.

#### No Render

O `render.yaml` descreve o serviço (Docker, plano grátis, verificação em `/api/health`, HTTPS e chave de sessão gerada pelo Render):

1. Em [render.com](https://render.com), entre com a conta do GitHub e libere o acesso a este repositório.
2. **New → Blueprint**, escolha o repositório e confirme.
3. Quando pedir, cole o `TMDB_READ_TOKEN` no campo do próprio Render.

Cada envio para o `main` publica de novo. No plano grátis o serviço "dorme" depois de 15 minutos sem visitas (a primeira visita seguinte demora uns 30 segundos) e o disco não é permanente: o banco SQLite recomeça a cada reinício. Os filmes e livros voltam sozinhos pelo TMDB e pelo Open Library, mas as contas e listas se perdem. Para guardá-las, aponte `BOOKMOVIE_SQLALCHEMY_DATABASE_URI` para um banco permanente.

#### Sem Docker

Use um servidor WSGI com o `wsgi.py`. No Windows, por exemplo:

```powershell
pip install waitress
waitress-serve --port 8000 wsgi:app
```

No Linux, o `gunicorn` já está no `requirements.txt`.

## Páginas

Cada tela tem um endereço próprio: dá para favoritar, compartilhar e usar o voltar e o avançar do navegador.

| Endereço | O que mostra |
|---|---|
| `/` | Início |
| `/catalogo` | Catálogo. Filtros no endereço: `tipo` (filme, livro), `busca`, `genero`, `ano`, `mostrar` (em-cartaz, em-breve, em-alta), `ordem` (adicionados, mais-novos, mais-antigos, melhor-avaliados, titulo, estreia, em-alta) e `pagina` |
| `/minha-lista` | Sua lista: `tipo`, `status` (quero, em-andamento, concluidos) e `pagina` |
| `/obra/<id>` | Página da obra: dados, nota da comunidade, sua lista, sua nota e sua resenha, sinopse, trailer, elenco, resenhas de todos e obras parecidas |
| `/perfil/<nome>` | Perfil público: números, retrospectiva do ano (`ano`), favoritos, concluídos recentemente e últimas resenhas |

## Estrutura do código

```
bookmovie/
  __init__.py      create_app(): monta o app (configuração, extensões, blueprints, erros, segurança, comandos)
  config.py        configuração padrão e chave das sessões
  extensions.py    db (SQLAlchemy) e migrate (Flask-Migrate)
  models.py        tabelas: works, users, user_works, app_state
  auth.py          sessão de login: current_user(), login_required (a sessão confere uma marca da conta, não só o id)
  security.py      cabeçalhos de segurança (Content-Security-Policy) e bloqueio de envios vindos de outros sites
  errors.py        erros em JSON na API e página de erro no site
  cli.py           comandos flask sync-cinemas e sync-books
  pages.py         páginas do site
  api/             rotas JSON em /api: auth, works, me, users (perfis), sources (busca, importação, sincronização) e health
  services/        regras do sistema: validação, consultas, obras, listas, contas, perfis e retrospectiva,
                   fontes externas, sincronização e limite de tentativas
  integrations/    clientes do TMDB e do Open Library (HTTP com nova tentativa e cache em memória)
  templates/       base.html, app.html, partials/ (topo, rodapé, janelas) e errors/
  static/          css/main.css, img/favicon.svg e js/ (core, components, features, views, main.js)
migrations/        migrações do banco (Flask-Migrate / Alembic)
tests/             testes (TMDB e Open Library são simulados: os testes nunca acessam a internet)
docs/screenshots/  imagens do README
wsgi.py            entrada para servidores de produção
Dockerfile         imagem de produção (gunicorn); docker-compose.yml sobe com volume para o banco
.github/workflows/ GitHub Actions: lint, testes e teste da imagem Docker
```

As rotas (`pages.py` e `api/`) só leem o pedido e devolvem a resposta. As regras ficam em `services/`, que usa `models.py` e `integrations/`.

## API

Todas as rotas da API começam com `/api`. Os erros seguem o formato `{"error": ..., "message": ...}`, com mensagens em português. Rotas marcadas com 🔒 exigem login (cookie de sessão). Envios (POST, PUT, PATCH, DELETE) vindos de outros sites são recusados com 403.

Uma **obra** tem: `kind` (`movie` ou `book`), `title`, `creator` (direção ou autoria), `year`, `genre`, `synopsis`, `cover_url`, `backdrop_url`, `pages` e `trending_rank` (só livros: posição em "em alta"), `in_theaters`, `coming_soon` e `release_date` (só filmes: estreia no Brasil, AAAA-MM-DD). Também traz `avg_rating` e `ratings_count` (notas de todos os usuários) e `my_status`, `my_rating` e `my_review` (do usuário logado). Os status são `want`, `in_progress` e `done`.

### Conta
| Método | Rota | Descrição |
|---|---|---|
| POST | `/api/auth/register` | Cria conta e já entra (`username` 3–30 caracteres, `password` 6–128) |
| POST | `/api/auth/login` | Entra (`username`, `password`) |
| POST | `/api/auth/logout` | Sai |
| GET | `/api/auth/me` | Usuário atual (`{"user": null}` se não estiver logado) |

### Catálogo
| Método | Rota | Descrição |
|---|---|---|
| GET | `/api/works` | Lista. Filtros: `kind`, `q` (título/criador), `genre`, `year`, `in_theaters=1`, `coming_soon=1`, `released=1` (sem as estreias futuras), `trending=1`; 🔒 `status` ou `mine=1` (sua lista). Ordenação: `sort` (title, creator, year, rating, genre, id, release_date, trending_rank) e `order` (asc/desc). Paginação: `page` e `per_page` (retorna `{items, page, per_page, total}`) |
| GET | `/api/works/stats?kind=` | Total, quantidade por tipo e por gênero, em cartaz, nota média |
| GET | `/api/works/<id>` | Detalhes |
| POST 🔒 | `/api/works` | Adiciona (obrigatórios: kind, title, creator) |
| PUT 🔒 / PATCH 🔒 | `/api/works/<id>` | Substitui / atualiza parcialmente |
| DELETE 🔒 | `/api/works/<id>` | Remove (apaga também as notas e listas dessa obra) |
| GET | `/api/works/<id>/extras` | Filmes do TMDB: duração, elenco e trailer (guardados em memória por 24 h). Livros do Open Library sem sinopse ou gênero: completa e salva |

### Resenhas e perfis (públicos)
| Método | Rota | Descrição |
|---|---|---|
| GET | `/api/works/<id>/reviews?page=&per_page=` | Resenhas da obra, das mais novas para as mais antigas: `username`, `rating`, `status`, `review`, `reviewed_at` |
| GET | `/api/users/<nome>` | Perfil: `user`, `stats` (como `/api/me/stats`, mais `reviews`), `favorites`, `recent`, `reviews` e `years` (anos com obras concluídas) |
| GET | `/api/users/<nome>/years/<ano>` | Retrospectiva: `total`, `by_kind`, `pages_read`, `rated`, `average_rating`, `reviews`, `months` (12 contagens por tipo), `top_genres`, `best` e `works` |

A retrospectiva usa a data em que cada obra foi marcada como concluída, no horário de Brasília. Voltar a obra para "em andamento" tira ela da retrospectiva.

### Fontes externas (TMDB e Open Library)
| Método | Rota | Descrição |
|---|---|---|
| GET | `/api/config` | `tmdb_enabled` e quando os cinemas e os livros em alta foram atualizados pela última vez |
| GET | `/api/search/movies?q=` | Busca filmes no TMDB. Cada resultado traz `in_catalog_id` se já estiver no catálogo |
| GET | `/api/search/books?q=` | Busca livros no Open Library (mesmo formato) |
| POST 🔒 | `/api/works/import` | Importa: `{"source": "tmdb", "external_id": "693134"}` ou `{"source": "openlibrary", "external_id": "/works/OL…W"}`. Se já existir, devolve o existente. Um filme cadastrado à mão com mesmo ano e mesmo título ou diretor é completado em vez de duplicado |
| POST | `/api/sync/cinemas` | Atualiza "Em cartaz" e "Em breve" se a última atualização tiver mais de 12 h. Com `{"force": true}` 🔒, atualiza na hora |
| POST | `/api/sync/trending-books` | Atualiza os livros em alta da semana se a última atualização tiver mais de 24 h. Com `{"force": true}` 🔒, atualiza na hora |

### Minha lista
| Método | Rota | Descrição |
|---|---|---|
| PUT 🔒 | `/api/me/works/<id>` | Define `status`, `rating` (0–10 ou null) e/ou `review` (até 5000 caracteres; vazio ou null apaga). Dar nota ou escrever resenha sem status marca como concluído |
| DELETE 🔒 | `/api/me/works/<id>` | Tira a obra da sua lista (a resenha vai junto) |
| GET 🔒 | `/api/me/stats?kind=` | Contagem por status (geral e por tipo), quantas você avaliou, sua nota média |

## Testes e qualidade

```powershell
pip install -r requirements-dev.txt
python -m pytest
ruff check .
ruff format .
```

A configuração do pytest e do ruff fica em `pyproject.toml`. O GitHub Actions (`.github/workflows/testes.yml`) roda o lint, os testes e sobe a imagem Docker a cada envio.

## Créditos

Dados de filmes: [TMDB](https://www.themoviedb.org). Este produto usa a API do TMDB, mas não é endossado nem certificado pelo TMDB. Dados de livros: [Open Library](https://openlibrary.org).

## Licença

[MIT](LICENSE): você pode usar, copiar e modificar o código, mantendo o aviso de copyright.
