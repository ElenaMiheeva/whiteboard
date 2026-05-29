# Whiteboard

Учебно-боевой клиент-серверный проект «Интерактивная доска для совместной работы в реальном времени».
Аналог Excalidraw / tldraw в упрощённом исполнении: несколько пользователей одновременно рисуют
на одной доске, изменения распространяются с задержкой ≤ 200 мс p95, с offline-поддержкой и ролевой моделью.

> Полная документация по разделам — в `docs/`. Этот README — точка входа для запуска и обзора.

---

## TL;DR

```bash
git clone <repo>
cd whiteboard
cp .env.example .env
make up           # docker-compose: api + web + postgres + redis + mailhog
make migrate      # alembic upgrade head
make seed         # 5 пользователей, 10 досок
open http://localhost:5173    # логин: alice@example.com / Password123!
```

OpenAPI: <http://localhost:8000/docs>. MailHog (заглушка писем): <http://localhost:8025>.

---

## Содержание

1. [Архитектура](#архитектура)
2. [Технологический стек](#технологический-стек)
3. [Структура проекта](#структура-проекта)
4. [Быстрый старт](#быстрый-старт)
5. [Переменные окружения](#переменные-окружения)
6. [Миграции и сид](#миграции-и-сид)
7. [Тесты и фаззинг](#тесты-и-фаззинг)
8. [Развёртывание в облаке](#развёртывание-в-облаке)
9. [Roadmap, ограничения, лицензия](#roadmap-ограничения-лицензия)

---

## Архитектура

**Модульный монолит** на FastAPI: REST для CRUD, WebSocket для real-time. Слияние правок —
через **CRDT (Yjs)**: на клиенте `yjs` + `y-websocket`, на сервере `pycrdt` (Rust-биндинг к `yrs`).
Снапшоты доски (`Y.encodeStateAsUpdate`) пишутся в Postgres каждые 30 секунд.
Cross-instance broadcast — через Redis pub/sub.

Диаграммы (Mermaid, рендерятся в GitHub):

Полная документация по разделам:

| # | Документ | Что внутри |
| --- | --- | --- |
| 1 | [docs/01_domain_analysis.md](docs/01_domain_analysis.md) | Класс задачи, сравнение Miro/Excalidraw/tldraw/FigJam, user stories, FR/NFR, риски |
| 2 | [docs/02_architecture_uml.md](docs/02_architecture_uml.md) | UML (Use Case / Component / Sequence / Deployment / ER / Class) + WebSocket-протокол |
| 3 | [docs/03_tech_stack.md](docs/03_tech_stack.md) | Стек и обоснования (React + Konva + Yjs / FastAPI + pycrdt / Postgres + Redis / Yandex Cloud) |
| 4 | [docs/04_implementation.md](docs/04_implementation.md) | Описание реализации: модули, поток данных, ключевые файлы |
| 5 | [docs/05_fuzzing.md](docs/05_fuzzing.md) | Schemathesis + WS-фаззер, цели, отчёт по найденным дефектам |
| 6 | [docs/06_versioning_docker_readme.md](docs/06_versioning_docker_readme.md) | Git-стратегия, Docker-практики, шаблоны GitHub |
| 7 | [docs/07_deployment.md](docs/07_deployment.md) | Деплой в Yandex Cloud: топология, terraform, CI/CD, чек-лист продакшн-готовности |

ASCII-эскиз главного потока:

```
 Browser                    FastAPI (api × N)         Postgres / Redis
 ┌──────────────┐  REST    ┌──────────────────┐     ┌────────────┐
 │ React + Konva│ ───────> │ /api/v1/*        │ ──> │ Postgres   │
 │   + Yjs      │ <─────── │ auth/boards/...  │     │ (snapshot) │
 │              │          │                  │     └────────────┘
 │ y-websocket  │ ═══WSS══>│ /ws/boards/{id}  │     ┌────────────┐
 │              │ <═══════ │ pycrdt YDocRoom  │ <─> │ Redis      │
 └──────────────┘          └──────────────────┘     │ pub/sub    │
                                                    └────────────┘
```

---

## Технологический стек

| Слой | Технологии |
| --- | --- |
| **Frontend** | React 18 · TypeScript 5.5 · Vite 5 · Konva 9 + react-konva · Yjs 13 + y-websocket · Zustand · TanStack Query · Tailwind 3 · react-hook-form + Zod |
| **Backend** | Python 3.12 · FastAPI 0.115 · Pydantic 2.8 · SQLAlchemy 2.0 (async) · asyncpg · Alembic · pycrdt 0.9 · redis-py · Argon2id · PyJWT · structlog |
| **БД** | PostgreSQL 16 (основное хранилище) · Redis 7.4 (pub/sub + rate limit + denylist) |
| **DevOps** | Docker (multi-stage) · docker-compose · GitHub Actions · Ruff · mypy · ESLint · Prettier · pre-commit |
| **Тесты** | pytest + pytest-asyncio + Testcontainers · Schemathesis (REST fuzz) · Vitest + RTL · Playwright (e2e) · Hypothesis (WS fuzz) |
| **Прод** | Yandex Cloud: Compute Cloud + ALB · Managed PostgreSQL · Managed Redis · Object Storage + CDN · Container Registry · Certificate Manager · Cloud DNS |

Подробное обоснование — [docs/03_tech_stack.md](docs/03_tech_stack.md).

---

## Структура проекта

```
whiteboard/
├── apps/
│   ├── api/                    # FastAPI монолит
│   │   ├── app/
│   │   │   ├── auth/           # регистрация, JWT, refresh, password reset
│   │   │   ├── boards/         # CRUD досок
│   │   │   ├── members/        # участники, роли, инвайты
│   │   │   ├── realtime/       # WebSocket, Yjs sync v1, pycrdt YDocRoom
│   │   │   ├── shared/         # db, redis, errors, middleware, ratelimit
│   │   │   ├── config.py
│   │   │   ├── main.py
│   │   │   └── seed.py
│   │   ├── alembic/            # миграции (env.py + versions/0001_initial.py)
│   │   ├── tests/
│   │   │   ├── unit/           # protocol varint, security
│   │   │   ├── integration/    # auth, RBAC, WS RBAC
│   │   │   └── fuzz/           # Schemathesis + WS-фаззер
│   │   ├── pyproject.toml
│   │   └── Dockerfile          # multi-stage: dev + prod
│   └── web/                    # React SPA
│       ├── src/
│       │   ├── api/            # ky-клиент с auto-refresh, TanStack Query
│       │   ├── board/          # useBoardSync, useShapes, Toolbar, ShapeRenderer
│       │   ├── components/     # Header, ProtectedRoute, ErrorState
│       │   ├── pages/          # Login, Register, Dashboard, Board, BoardSettings, …
│       │   ├── store/          # Zustand
│       │   └── types.ts
│       ├── e2e/                # Playwright
│       ├── vite.config.ts
│       ├── nginx.conf
│       └── Dockerfile          # build SPA → nginx
├── packages/
│   └── shared/                 # Zod-схемы WS-событий, TS-модель Shape
├── infra/
│   └── docker-compose.yml
├── docs/                       # 7 разделов: domain, UML, stack, impl, fuzz, ci/docker, deploy
├── .github/
│   ├── workflows/ci.yml        # lint + test + fuzz + build
│   ├── PULL_REQUEST_TEMPLATE.md
│   ├── ISSUE_TEMPLATE/
│   ├── CODEOWNERS
│   └── dependabot.yml
├── Makefile                    # make up / migrate / seed / test / lint
├── .env.example
├── .pre-commit-config.yaml
├── pnpm-workspace.yaml
├── package.json
├── CONTRIBUTING.md
├── LICENSE
└── README.md
```

---

## Быстрый старт

### Требования

- Docker 24+ и Docker Compose v2.
- (Опционально для не-Docker dev) Python 3.12, Node 20, pnpm 9, uv 0.4.

### Шаги

```bash
git clone <repo-url>
cd whiteboard
cp .env.example .env
# отредактируйте JWT_SECRET (>= 32 случайных символа)

make up
make migrate
make seed
```

После `make up` доступны:

| Сервис | URL |
| --- | --- |
| Web (Vite dev) | <http://localhost:5173> |
| API (FastAPI) | <http://localhost:8000> |
| OpenAPI docs | <http://localhost:8000/docs> |
| Healthcheck | <http://localhost:8000/healthz> |
| MailHog UI | <http://localhost:8025> |
| Postgres | `localhost:5432` (user `whiteboard`, db `whiteboard`) |
| Redis | `localhost:6379` |

Тестовые пользователи (после `make seed`):

| Email | Пароль |
| --- | --- |
| `alice@example.com` | `Password123!` |
| `bob@example.com` | `Password123!` |
| `carol@example.com` | `Password123!` |
| `dave@example.com` | `Password123!` |
| `erin@example.com` | `Password123!` |

---

## Переменные окружения

Полный список — в [.env.example](.env.example). Самые важные:

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `JWT_SECRET` | — (обязательно) | секрет HS256, ≥ 32 случайных символа |
| `JWT_ACCESS_TTL_MINUTES` | `15` | время жизни access-токена |
| `JWT_REFRESH_TTL_DAYS` | `14` | время жизни refresh-токена |
| `DATABASE_URL` | `postgresql+asyncpg://…` | DSN Postgres |
| `REDIS_URL` | `redis://localhost:6379/0` | DSN Redis |
| `ALLOWED_ORIGINS` | `http://localhost:5173` | CORS-whitelist (запятая-разделённый) |
| `FRONTEND_URL` | `http://localhost:5173` | базовый URL фронта для построения invite-ссылок и (в будущем) password-reset |
| `RATE_LIMIT_LOGIN_PER_MINUTE` | `10` | лимит попыток входа на IP |
| `RATE_LIMIT_WS_MESSAGES_PER_SEC` | `200` | лимит сообщений на WS-соединение |
| `YDOC_SNAPSHOT_INTERVAL_SEC` | `30` | как часто записывать снапшот доски |
| `SENTRY_DSN` | — | DSN Sentry (опционально) |

В проде секреты приезжают из **Yandex Lockbox** через переменные окружения VM.

---

## Миграции и сид

```bash
make migrate                                  # alembic upgrade head
make migrate-create m="add_some_table"        # autogenerate revision
make downgrade                                # alembic downgrade -1
make seed                                     # python -m app.seed
```

Сидер очищает базу и создаёт 5 пользователей, 10 досок (по 2 на каждого), 20-50 фигур на каждую,
случайных участников с ролями `OWNER/EDITOR/VIEWER`. Скрипт идемпотентен — повторный запуск
сбросит данные.

---

## Тесты и фаззинг

```bash
make test                # unit + integration backend + frontend
make test-api            # только pytest (unit + integration + api)
make test-fuzz           # Schemathesis по OpenAPI + WS-фаззер
make test-web            # Vitest + Playwright
```

Покрытие — в `apps/api/coverage.xml` после `make test-api`. Целевые значения:

- backend: ≥ 80% line, ≥ 70% branch на core-модулях (`auth`, `members`, `realtime`).
- frontend: ≥ 60% line на сторах и хуках.

Подробности по фаззингу — [docs/05_fuzzing.md](docs/05_fuzzing.md).

---

## Развёртывание в облаке

Прод-инфраструктура — **Yandex Cloud**: Compute Cloud × 2 за Application Load Balancer,
Managed Service for PostgreSQL (HA), Managed Service for Redis, Object Storage + Cloud CDN
для статики SPA, Container Registry для образов, Certificate Manager для TLS.

Полный план развёртывания, манифесты `terraform`, CI-секреты, чек-лист продакшен-готовности —
в [docs/07_deployment.md](docs/07_deployment.md).

Деплой триггерится тегом релиза:

```bash
git tag v0.1.0
git push --tags
# GitHub Actions → docker build → push в cr.yandex → перекат Instance Group
```

---

## Roadmap, ограничения, лицензия

### Что уже работает

**Auth и доски**
- Регистрация / логин / refresh JWT с ротацией / logout / password reset (заглушка)
- CRUD досок, soft-delete, список «моих и чужих» с ролью
- Ролевая модель `OWNER / EDITOR / VIEWER` на REST и WS (защита от IDOR-oracle: 404 вместо 403 на чужой ресурс)
- Инвайты по ссылке (фронт-URL) и по email с TTL и одноразовым использованием

**Real-time доска**
- WebSocket по стандарту Yjs sync protocol v1 (SyncStep1/2 + Update)
- При connect сервер шлёт полный стейт через `SyncStep2`, потом `SyncStep1` для дельты от клиента (offline-edits из IndexedDB не теряются)
- Periodic snapshot в Postgres каждые 30 с
- Presence: курсоры других участников (с цветом и именем), список «кто на доске»
- Авто-реконнект с экспоненциальным backoff + IndexedDB-персистанс
- Cross-instance broadcast через Redis pub/sub

**UI и инструменты рисования**
- Канвас на Konva, 8 инструментов: select, pen, rect, ellipse, line, arrow, text, sticker
- Три color picker'а: заливка (с «прозрачным»), контур, цвет шрифта — применяются к выделенной фигуре или становятся дефолтом для следующих; 16 пресетов + произвольный через нативный `<input type="color">`
- Светлая и тёмная темы с плавным переходом и no-flash при загрузке (inline-script в `<head>`); запоминание выбора в `localStorage`
- Удаление выделенного (Del/Backspace или иконка); полная очистка листа с подтверждением и откатом через Cmd/Ctrl+Z
- Undo/redo (Y.UndoManager с `trackedOrigins={"local"}`)
- Hotkeys: Cmd/Ctrl+Z / Shift+Z / Y, Del/Backspace, Esc

**Инфра и качество**
- Docker multi-stage для api (dev/prod) и web (build → nginx)
- docker-compose локального стека с healthcheck'ами и MailHog
- CI на GitHub Actions: lint + unit + integration + fuzz (Schemathesis + WS-fuzzer) + docker build
- Тесты RBAC, IDOR, WebSocket policy violation (VIEWER не может слать CRDT-апдейты — close 1008)

### Что в roadmap

- Стейтфул-фаззинг Schemathesis с OpenAPI `links`
- Atheris coverage-guided для `decode_sync_message`
- Transform handles (resize/rotate) для выбранной фигуры
- Загрузка изображений на доску (Yandex Object Storage)
- Группировка фигур, copy/paste, экспорт в PNG/SVG
- AI-распознавание sketch → shape
- Шаблоны досок и маркетплейс плагинов
- Полная мобильная PWA с touch-инструментами

### Известные ограничения

- Фигуры **не реляционно нормализованы** — живут в `Y.Doc`. Полная история правок видна
  только через хранение лога апдейтов (включить можно опцией `YDOC_KEEP_UPDATES_LOG=true`,
  по умолчанию отключено для экономии места).
- Cross-instance presence (курсоры) не критичен и трансляцию между инстансами для presence
  можно отключить, если RTT через Redis оказывается выше прямой WS-доставки.
- Нет e2e-encryption: сервер видит фигуры. Это сознательный компромисс для упрощения
  модерации и аудита; см. трейд-офф в [docs/01_domain_analysis.md](docs/01_domain_analysis.md).

### Лицензия

[MIT](LICENSE) © Whiteboard authors

---

## Вклад

Гайд для контрибьюторов, формат коммитов, политика веток — в [CONTRIBUTING.md](CONTRIBUTING.md).
