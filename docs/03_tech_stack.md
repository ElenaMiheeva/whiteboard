# Раздел 3. Программный стек

> Артефакт: фиксация технологий, версий и обоснований выбора. Каждая позиция — это коммитмент: на этих библиотеках мы пишем код раздела 4. Для каждой категории приведены 2–3 рассмотренные альтернативы и причина отказа.

Принцип выбора, общий для всех слоёв:
1. **Сначала зрелость, потом мода.** Только библиотеки в продакшн-использовании ≥ 2 лет с активным мейнтейнером.
2. **Совместимость с CRDT/Yjs** (решение раздела 2.1.3) — стек не должен мешать Yjs-протоколу.
3. **Бюджет 0 ₽/мес** на инфраструктуру — поэтому всё, что можно, селф-хост в одном контейнере; managed только Postgres и Redis на free-tier.
4. **Команда из 1 человека** — no-magic стек, всё по-явно, генерация типов по схемам, чтобы IDE подсказывала.

---

## 3.1. Frontend

| Слой | Выбор | Версия (на 2026-05) | Назначение |
| --- | --- | --- | --- |
| Язык | **TypeScript** | 5.5 (strict) | Статическая типизация |
| Сборщик | **Vite** | 5.x | Dev-сервер с HMR, prod-bundling через Rollup |
| UI-фреймворк | **React** | 18.3 | SPA, экосистема, опыт автора |
| Роутинг | **React Router** | 6.26 | Декларативные маршруты, code-splitting |
| State (UI) | **Zustand** | 4.5 | Лёгкий store, нет boilerplate Redux |
| State (server cache) | **TanStack Query** | 5.x | Кэш REST-запросов, ретраи, инвалидация |
| Канвас | **Konva.js** + `react-konva` | 9.x / 18.x | 2D-сцена, события, transformer (drag/resize) |
| CRDT | **Yjs** + `y-indexeddb` | 13.6 / 9.x | Документ доски, локальный персистанс |
| WS-клиент CRDT | **y-websocket** | 2.x | Стандартный клиент для Yjs sync protocol v1 |
| Формы | **react-hook-form** + **Zod** | 7.x / 3.x | Валидация форм, общая со схемами бэкенда |
| Стили | **Tailwind CSS** | 3.4 | Utility-first, быстрый прототайпинг, нет CSS-in-JS-overhead |
| Иконки | **lucide-react** | latest | Tree-shakable SVG |
| HTTP-клиент | **ky** | 1.x | Thin-обёртка над `fetch`, ретраи, удобный API |
| Утилиты времени | **date-fns** | 3.x | Малый bundle vs moment |
| Темизация | **CSS-переменные + `darkMode: "class"` Tailwind** | — | Semantic-токены `bg/panel/fg/muted/subtle/line/canvas/accent` определены в `:root` и `.dark`. Переключение — Zustand-стор `useThemeStore` с persist, no-flash inline-script в `<head>` применяет класс до первого пейнта |
| Тесты unit | **Vitest** | 1.x | Совместим с Vite, быстрее Jest |
| Тесты компонентов | **React Testing Library** | 16.x | Стандарт |
| Тесты e2e | **Playwright** | 1.45+ | Multi-browser, multi-context (для теста двух пользователей одновременно) |

### 3.1.1. Почему React, а не Vue/Svelte/Solid

| Критерий | **React** ✅ | Vue 3 | Svelte 5 | Solid |
| --- | --- | --- | --- | --- |
| Размер сообщества и пакетов под канвас | максимум | средний | малый | малый |
| Готовые wrapper'ы для Konva | `react-konva` (зрелый) | `vue-konva` (есть, но реже обновляется) | нет официального | нет |
| Готовые гайды по Yjs + UI-фреймворку | максимум (Yjs docs ссылаются на React) | средний | редко | редко |
| Тратится bundle на boilerplate | средний | малый | минимум | минимум |
| Опыт автора и пул контракторов на дальнейшее развитие | максимум | средний | малый | малый |

React выбран ради `react-konva` и обширного количества примеров интеграции с Yjs (Excalidraw, tldraw — оба React). Меньший bundle Svelte/Solid не стоит риска переписать готовые рецепты.

### 3.1.2. Почему Zustand, а не Redux Toolkit / Jotai / MobX

- **Redux Toolkit** — отличный, но для нашего размера (UI-state небольшой) добавляет избыточный слой actions/reducers.
- **Jotai** — atoms хороши для тонко-зернистого state, но для глобального состояния «текущая доска / активный инструмент / список комнат» Zustand-стор проще.
- **MobX** — решение из 2018 года, лишняя магия (Proxy, observers).

`Zustand` даёт `create((set,get)=>({}))` — три строки на стор, нет провайдеров, тестируется без обёрток.

### 3.1.3. Почему Konva, а не Fabric.js / PixiJS / native Canvas / SVG

| Кандидат | Сильные стороны | Слабые стороны | Вердикт |
| --- | --- | --- | --- |
| **Konva** ✅ | Рисуем на 2D Canvas, есть `Transformer` (resize/rotate handles), события «hit-detection» из коробки, `react-konva` | Не WebGL — на 5к фигур начнёт лагать | Подходит: NFR — до 1к фигур на доску |
| Fabric.js | Богатый API, текст и SVG-импорт | Реже обновляется (v6 в active dev), хуже TS-типы | Альтернатива, но Konva зрелее |
| PixiJS | WebGL, очень быстрый | Нацелен на игры, нет встроенного transformer/hit-test для UI-объектов — пришлось бы писать самому | Излишен для FR |
| Native Canvas | Минимум зависимостей | Hit-detection и трансформации с нуля = огромный объём кода | Плохой trade-off для team-of-one |
| SVG (DOM) | Доступность из коробки, события на узлах | На 1к узлов DOM начинает тормозить, нет batched render | Не подходит для нашего масштаба |

### 3.1.4. Почему Yjs, а не Automerge / replikativ / собственный

| Кандидат | За | Против | Вердикт |
| --- | --- | --- | --- |
| **Yjs** ✅ | Самая зрелая JS CRDT (2017+), pycrdt-биндинг для Python через `yrs` (Rust-порт), отличный sync protocol с offline | API чуть низкоуровневый | Стандарт индустрии |
| Automerge 2.x | Хороший Rust-движок, JSON-подобное API | На 5–10× больше bandwidth, чем Yjs, при типичных обновлениях; Python-биндинг менее зрелый | Хуже по latency |
| Loro (новый) | Современная архитектура, маленький snapshot | Молодой (2024), Python-биндинга нет | Подождать |
| Свой CRDT | Полный контроль | Полтора года инженера | Нет |

### 3.1.5. UI-инструменты: ColorPicker и ThemeToggle

В тулбаре доски используются два кастомных компонента:

- **`ColorPicker`** (`apps/web/src/board/ColorPicker.tsx`) — попап с 16 пресет-цветами (нейтральные + насыщенные + пастельные), кнопкой «без заливки» (transparent) и нативным `<input type="color">` для произвольного оттенка. Закрывается по клику снаружи и Escape. Используется трижды в тулбаре: для **заливки**, **контура/линии** и **цвета шрифта**. Логика применения (`applyColor` в `pages/Board.tsx`) — если есть выделение, цвет применяется к фигуре и становится дефолтом; если нет — просто запоминается как дефолт для следующих фигур.
- **`ThemeToggle`** (`apps/web/src/components/ThemeToggle.tsx`) — кнопка в хедере с иконкой `Moon`/`Sun`. Через `useEffect` синхронизирует стор `useThemeStore` (Zustand+persist под ключом `wb.theme`) с классом `dark` на `<html>`. Для no-flash дублируется inline-скрипт в `index.html`, который читает `localStorage` ещё до подключения React.

### 3.1.6. Почему Tailwind, а не shadcn/ui / Mantine / MUI / styled-components

- **MUI / Mantine / Chakra** — готовые компоненты, но тяжёлый bundle (~200 КБ) и навязанный дизайн-токен. Для нашей минималистичной UI-палитры (логин/дашборд + полный канвас на остальное) — overkill.
- **styled-components / Emotion** — runtime CSS-in-JS добавляет ms на гидратацию.
- **shadcn/ui** хороший выбор поверх Tailwind, можно добавить позже как набор копи-паст компонентов; не отдельная зависимость.
- **Tailwind** — компилируется в статические классы, tree-shake даёт ~10 КБ итогового CSS, идеален для прототайпа.

---

## 3.2. Backend

| Слой | Выбор | Версия (на 2026-05) | Назначение |
| --- | --- | --- | --- |
| Язык | **Python** | 3.12 | Выбор пользователя |
| Web-фреймворк | **FastAPI** | 0.115+ | REST + WebSocket, OpenAPI авто, async |
| ASGI-сервер (dev) | **uvicorn** | 0.30+ | Легче, быстрый рестарт |
| ASGI-сервер (prod) | **uvicorn** через **gunicorn** worker | gunicorn 22 | Несколько воркеров с graceful reload |
| Валидация / DTO | **Pydantic** | 2.8+ | Базовый класс для всех схем, совместим с FastAPI |
| ORM | **SQLAlchemy 2.0** (async) | 2.0+ | Зрелый, типизированный, async-драйвер `asyncpg` |
| Миграции | **Alembic** | 1.13+ | Идёт с SQLAlchemy, autogenerate |
| Async PG-драйвер | **asyncpg** | 0.29+ | Самый быстрый Python PG-драйвер |
| Async Redis | **redis-py** | 5.x (asyncio) | pub/sub, rate limit, denylist |
| CRDT | **pycrdt** | 0.9+ | Биндинг к `y-crdt` (Rust), API совместим с Yjs sync protocol v1 |
| Хеширование паролей | **argon2-cffi** | 23.x | Argon2id, реко OWASP |
| JWT | **PyJWT** | 2.9+ | Подпись HS256/RS256 |
| Email (заглушка) | **MailHog** в dev (SMTP) | latest | Заглушка для писем сброса пароля |
| Логирование | **structlog** | 24.x | Структурированные JSON-логи |
| Конфиг | **pydantic-settings** | 2.x | `.env` → типизированный объект |
| Rate limiting | **slowapi** или собственный middleware на Redis | 0.1.9 | Per-IP/per-user лимиты |
| Тесты | **pytest** + `pytest-asyncio` | 8.x / 0.23+ | Async-поддержка |
| Фикстуры контейнеров | **Testcontainers-Python** | 4.x | Поднимать PG/Redis в тестах |
| HTTP-тестклиент | **httpx** | 0.27+ | Async, совместим с FastAPI TestClient |
| Фаззинг REST | **Schemathesis** | 3.x | По OpenAPI |
| Coverage | **coverage.py** + `pytest-cov` | 7.x | Метрики покрытия (для раздела 5) |

### 3.2.1. Почему FastAPI, а не Django / Flask / Starlette / Litestar

| Кандидат | За | Против | Вердикт |
| --- | --- | --- | --- |
| **FastAPI** ✅ | Async из коробки, OpenAPI/JSON Schema авто (= кормит Schemathesis), WebSocket нативно, Pydantic 2 | Чуть «магичный» dependency-injection | Лучший общий счёт |
| Django + DRF + Channels | Огромная экосистема, admin, миграции встроены | Async-история сложнее, OpenAPI не из коробки, Channels — отдельный мир для WS | Тяжеловес |
| Flask | Простой, гибкий | Async — extension, нет WS из коробки, OpenAPI вручную | Шаг назад от FastAPI |
| Starlette (без FastAPI) | Нативная база | Нет автогенерации схем, нет валидации запросов | Зачем, если FastAPI поверх него |
| Litestar | Современный конкурент FastAPI, чище DI | Меньше экосистема, меньше тулинга (Schemathesis, Sentry) | Не сейчас |

FastAPI — единственный, который одновременно даёт нативный WebSocket-эндпоинт **и** OpenAPI 3.1, с которым Schemathesis работает без танцев.

### 3.2.2. Почему SQLAlchemy 2.0 (async), а не Tortoise / SQLModel / raw asyncpg

| Кандидат | За | Против | Вердикт |
| --- | --- | --- | --- |
| **SQLAlchemy 2.0** ✅ | Зрелый, типизированный (PEP 484), async, прозрачный SQL, мощные миграции | Кривая обучения круче | Стандарт |
| Tortoise ORM | Django-подобный API, async из коробки | Меньше сообщество, миграции (Aerich) менее зрелые | Риск |
| SQLModel | «Pydantic + SQLAlchemy» сахар | На реальных проектах быстро упирается в ограничения; модели Pydantic ≠ модели SQLA | Не выгодно поверх SA 2.0 типизации |
| raw `asyncpg` | Максимум контроля и скорости | Миграции вручную, реляционные связи руками | Подходит для микро-сервиса, не для CRUD-приложения |

### 3.2.3. Почему pycrdt, а не отдельный Node-сервис с y-websocket

Решение из ответов в обсуждении: **один сервис, всё на Python**.

- **pycrdt** оборачивает `y-crdt` (Rust-порт Yjs от создателей y-crdt) — нативная скорость, протокольно совместим с Yjs.
- Не приходится поднимать второй контейнер, второй пайплайн в CI, делиться JWT-секретом.
- Риск (R-10 из раздела 1): pycrdt моложе, чем y-websocket. Митигирование:
  - Закрепляем точную версию (`pycrdt==0.9.x`), обновляем осознанно.
  - Изолируем pycrdt в `app/realtime/ydoc_room.py` (~200 строк) с полным юнит-тестом по golden-файлам Yjs sync protocol.
  - Если pycrdt подведёт, переезд на отдельный Node-сервис локализован: меняется один модуль и Dockerfile.

### 3.2.4. WebSocket: FastAPI native vs Socket.IO vs python-socketio

- **FastAPI native** ✅ — `@app.websocket("/ws/...")`, поддерживает бинарные/текстовые фреймы напрямую, идеально под Yjs sync protocol.
- **Socket.IO / python-socketio** — добавляет свой transport-протокол (engine.io polling fallback), несовместим с готовым `y-websocket` JS-клиентом без проксирования.
- **websockets** (standalone) — хороший минималистичный фреймворк, но без HTTP-маршрутизации; нам нужен и REST.

---

## 3.3. База данных и инфраструктура хранения

| Слой | Выбор | Версия | Назначение |
| --- | --- | --- | --- |
| OLTP БД | **PostgreSQL** | 16 | Основное хранилище |
| Кэш / pub-sub / rate-limit | **Redis** | 7.4 | Cross-instance broadcast, rate limit token bucket, refresh-token denylist |
| Файловое хранилище | **Не используем для пользовательских файлов на старте** | — | Нет загрузок изображений в MVP. Для статики SPA — **Yandex Object Storage** (S3-совместимое) с раздачей через **Yandex Cloud CDN** |
| Миграции | Alembic + `alembic-utils` | 1.13 / 0.8 | Управление триггерами и enum |

### 3.3.1. Почему Postgres, а не MySQL / SQLite / MongoDB

- **Postgres**: JSONB (для `audit_log.meta`), enum для ролей, native UUID, advisory locks (могут пригодиться для realtime), RLS если захотим жёстче. Managed на Fly/Neon/Supabase бесплатно.
- **MySQL**: исторически слабее в JSONB и расширениях. Не бывает преимуществ под нашу задачу.
- **SQLite**: не выдержит несколько uvicorn-воркеров с одновременной записью; ничего не даёт нам сверх Postgres в продакшене.
- **MongoDB**: документная — модель данных у нас реляционная (User ↔ Board ↔ Member), JOIN-ы естественны. Ярким был бы выбор лишь если бы мы хранили фигуры тут (мы не храним).

### 3.3.2. Почему Redis

Конкретные применения, без которых сложно:
- **pub/sub-канал `board:{id}:updates`** — единственный простой способ broadcast'нуть CRDT-апдейт между двумя инстансами FastAPI.
- **rate limit token bucket** на ключе `rl:{user_id}:{endpoint}` с TTL — atomic-инкремент дешевле, чем Postgres.
- **refresh-token denylist** — блокировать ротированные токены, не задевая critical-path Postgres.

Альтернативы:
- **Postgres LISTEN/NOTIFY** — работает, но неудобно: подписка на канал на каждом коннекте, payload ограничен 8000 байт. Плохо масштабируется.
- **NATS / RabbitMQ** — overkill, нужно отдельно платить/админить.

---

## 3.4. Аутентификация и безопасность

| Аспект | Выбор | Обоснование |
| --- | --- | --- |
| Хеширование паролей | **Argon2id** через `argon2-cffi` (memory=64 MiB, t=3, parallelism=2) | OWASP ASVS L2; bcrypt ограничен 72 байтами, scrypt уступает в ASIC-стойкости |
| Токены | **JWT** access (15 мин, HS256) + opaque **refresh** (UUID, 14 дней, хранится только хеш в БД) | Access — stateless, refresh — отзывный |
| Хранение refresh | **HttpOnly + Secure + SameSite=Lax cookie** | Защита от XSS; SameSite=Lax достаточен (нет cross-site CSRF на GET для нас) |
| CSRF | **Double-submit cookie** для state-changing REST + проверка `Origin` для WebSocket | XSS-устойчиво при HttpOnly refresh |
| CORS | Whitelist: `https://app.example.com`, без `*`; для WS — `Origin` whitelist на стороне FastAPI | Защита от cross-site WS hijacking |
| RBAC | Уровень доски (`OWNER/EDITOR/VIEWER`); проверка в `Depends(require_role(BoardRole.EDITOR))` | Явный, тестируемый |
| Аудит | `AUDIT_LOG` запись для логина, смены роли, удаления доски, отказа в WS-сообщении | Для расследования инцидентов |
| Rate limiting | login: 10 req/min/IP; refresh: 30/min/IP; WS: 200 msg/sec/conn | Защита от brute-force и спама |
| Headers | `Strict-Transport-Security`, `X-Content-Type-Options`, `Referrer-Policy`, `Content-Security-Policy` | Базовая гигиена; CSP — `default-src 'self'` + WS endpoint |
| Секреты | `.env` локально, env vars в Fly secrets — никогда в репо | `.env.example` коммитим как шаблон |

---

## 3.5. Инфраструктура и DevOps

| Слой | Выбор | Назначение |
| --- | --- | --- |
| Контейнеризация | **Docker** + multi-stage | Минимальный финальный образ, distroless или python:3.12-slim |
| Локальный orchestrator | **docker-compose** | api, web, postgres, redis, mailhog |
| Process mgmt в проде | **Yandex Compute Cloud** (Instance Group + Application Load Balancer) | См. раздел 7 |
| Container Registry в проде | **Yandex Container Registry** | Приватный реестр для образов api |
| Managed БД | **Yandex Managed Service for PostgreSQL** | См. раздел 7 |
| Managed Redis | **Yandex Managed Service for Redis** | См. раздел 7 |
| Static hosting + CDN | **Yandex Object Storage + Cloud CDN** | Раздача SPA bundle |
| TLS-сертификаты | **Yandex Certificate Manager** (managed Let's Encrypt) | Привязка к ALB |
| DNS | **Yandex Cloud DNS** | Зоны `app.example.ru`, `api.example.ru` |
| CI | **GitHub Actions** | Бесплатные минуты для public репо |
| Линтер Python | **Ruff** | Быстрее flake8 в 100 раз, заменяет flake8 + isort + pyupgrade |
| Форматтер Python | **Ruff format** | Совместим с Black, в 30× быстрее |
| Type checker Python | **mypy** в `--strict` для core-модулей, `--no-strict` для тестов | Ловит баги до тестов |
| Линтер TS | **ESLint** + `@typescript-eslint` + `eslint-plugin-react-hooks` | Стандарт |
| Форматтер TS | **Prettier** | Стандарт |
| Pre-commit | **pre-commit** framework | Запуск Ruff/ESLint/Prettier перед коммитом |
| Зависимости Python | **uv** (вместо pip + poetry) | В 10–100× быстрее, lock-file, активно развивается Astral |
| Зависимости JS | **pnpm** | Быстрее npm/yarn, экономит диск через жёсткие ссылки |
| Монорепо | **pnpm workspace** + `apps/*`, `packages/*` | Единый `pnpm install`, общие типы |
| Conventional Commits | **commitlint** + commitizen опционально | Структурированная история |

### 3.5.1. Почему uv, а не pip/poetry/pdm

- **pip + venv** — нет lock-файла, нет dev/prod-разделения зависимостей.
- **poetry** — стандарт несколько лет, но медленный resolver и регулярные ломающие апдейты.
- **pdm** — хороший конкурент, но меньше momentum.
- **uv** — Rust-движок, lock-файл, drop-in для pip и pyproject.toml, явное разделение групп зависимостей. С 2024 — выбор по умолчанию для новых проектов.

### 3.5.2. Почему Ruff, а не flake8/black/pylint

- Ruff — единый бинарь, ловит то же, что flake8 + isort + pyupgrade + pydocstyle, и форматирует совместимо с Black.
- На реальном репо проходит за секунды, что важно для pre-commit и CI.

---

## 3.6. Тестирование

Стратегия: **тестовая пирамида + фаззинг отдельным слоем (раздел 5)**.

| Уровень | Инструменты | Где живут |
| --- | --- | --- |
| **Unit** Python | pytest, `pytest-asyncio`, `pytest-mock` | `apps/api/tests/unit/` |
| **Unit** TS | Vitest | `apps/web/src/**/*.test.ts(x)` |
| **Integration** Python | pytest + Testcontainers (Postgres + Redis) | `apps/api/tests/integration/` |
| **Contract / API** | Schemathesis в режиме «conformance» (без фаззинга) | `apps/api/tests/api/` |
| **Component** | React Testing Library + Vitest jsdom | колокейтные `*.test.tsx` |
| **E2E** | Playwright (multi-browser) с двумя контекстами для теста collab | `apps/web/e2e/` |
| **Fuzz** | Schemathesis + own WS fuzzer (раздел 5) | `apps/api/tests/fuzz/` |
| **Coverage** | coverage.py + c8/Vitest coverage | CI artefact |

Целевые метрики покрытия:
- backend: ≥ 80% line, ≥ 70% branch на core-модулях (`auth`, `members`, `realtime`).
- frontend: ≥ 60% line на сторах и хуках; компоненты на 100% не гоним — это бессмысленно.

E2E-сценарий «two users collaborate» через `browser.newContext()` × 2 в одном Playwright-тесте — главный smoke-тест real-time слоя.

---

## 3.7. Структура монорепо

Решение: **монорепо** на `pnpm workspace`. Альтернатива — два независимых репозитория. Обоснование выбора монорепо:

| Аргумент | Монорепо ✅ | Два репо |
| --- | --- | --- |
| Общие типы (Pydantic ↔ Zod ↔ TS-types) | один пакет `@whiteboard/shared` с генерацией | копи-паст или npm-публикация |
| Сквозные изменения (новый WS-event добавляется в схему, типы и обработчики) | один PR | три PR в трёх репо |
| Сложность CI | один пайплайн с условными шагами | два пайплайна |
| Размер репо | ~ 80 МБ | по 40 МБ | 
| Команда из 1 человека | удобнее | избыточно |

Дерево:

```
whiteboard/
├── apps/
│   ├── web/                 # React SPA
│   │   ├── src/
│   │   ├── e2e/             # Playwright
│   │   ├── public/
│   │   ├── index.html
│   │   ├── vite.config.ts
│   │   ├── package.json
│   │   └── tsconfig.json
│   └── api/                 # FastAPI монолит
│       ├── app/
│       │   ├── auth/
│       │   ├── boards/
│       │   ├── members/
│       │   ├── realtime/
│       │   ├── shared/
│       │   └── main.py
│       ├── alembic/
│       │   ├── versions/
│       │   └── env.py
│       ├── tests/
│       │   ├── unit/
│       │   ├── integration/
│       │   ├── api/
│       │   └── fuzz/
│       ├── pyproject.toml
│       └── Dockerfile
├── packages/
│   └── shared/              # общие типы и константы
│       ├── src/
│       │   ├── ws-events.ts
│       │   ├── api-types.ts # генерится из OpenAPI
│       │   └── index.ts
│       └── package.json
├── infra/
│   ├── docker-compose.yml
│   ├── docker-compose.test.yml
│   └── fly/
│       ├── fly.api.toml
│       └── fly.web.toml
├── .github/
│   └── workflows/
│       ├── ci.yml
│       ├── deploy-api.yml
│       └── deploy-web.yml
├── docs/
│   ├── 01_domain_analysis.md
│   ├── 02_architecture_uml.md
│   ├── 03_tech_stack.md
│   ├── 04_implementation.md
│   ├── 05_fuzzing.md
│   ├── 06_versioning_docker_readme.md
│   └── 07_deployment.md
├── .env.example
├── .gitignore
├── .pre-commit-config.yaml
├── pnpm-workspace.yaml
├── package.json             # корневой, scripts (lint:all, test:all)
├── Makefile                 # `make up`, `make migrate`, `make seed`
└── README.md
```

### 3.7.1. Генерация типов между Python и TypeScript

| Что генерим | Чем | Когда |
| --- | --- | --- |
| TS-клиент REST из OpenAPI | `openapi-typescript` (генерирует только типы, без runtime) | команда `pnpm gen:api`, в CI как проверка «типы свежие» |
| TS-схемы для WS-сообщений | руками в `packages/shared/src/ws-events.ts` (Zod-схемы) | при изменении WS-протокола |
| Pydantic-схемы для WS на Python | руками в `apps/api/app/realtime/schemas.py` | при изменении WS-протокола |

WS-схемы дублируются (Pydantic + Zod), потому что это две runtime-валидации в двух разных рантаймах. Контроль соответствия — снэпшот-тест в CI: сериализуем пример сообщения каждой стороной и сравниваем.

---

## 3.8. Сводная таблица — ключевые версии

Эту таблицу копируем в `README.md` и в `apps/*/pyproject.toml` / `package.json`.

```
Python              3.12
Node                20 LTS
pnpm                9
uv                  0.4
PostgreSQL          16
Redis               7.4

FastAPI             0.115
Pydantic            2.8
SQLAlchemy          2.0
asyncpg             0.29
alembic             1.13
pycrdt              0.9
argon2-cffi         23.1
PyJWT               2.9
structlog           24.1

React               18.3
Vite                5.4
TypeScript          5.5
Konva               9.3
react-konva         18.2
yjs                 13.6
y-websocket         2.0
y-indexeddb         9.0
zustand             4.5
@tanstack/react-query 5.51
react-router-dom    6.26
zod                 3.23
react-hook-form     7.52
tailwindcss         3.4
ky                  1.5

pytest              8.3
pytest-asyncio      0.23
testcontainers      4.7
schemathesis        3.36
ruff                0.6
mypy                1.11

vitest              2.0
@testing-library/react 16.0
playwright          1.46
eslint              9.x
prettier            3.3
```

---

## 3.9. Резюме раздела

- **Frontend**: React 18 + TS + Vite + Konva + Yjs/y-websocket + Zustand + TanStack Query + Tailwind. Альтернативы (Vue/Svelte/Fabric/PixiJS/Automerge) рассмотрены и отклонены с явными причинами.
- **Backend**: FastAPI + Pydantic 2 + SQLAlchemy 2 (async) + asyncpg + Alembic + pycrdt + redis-py + Argon2 + PyJWT.
- **Хранилище**: Postgres 16 (основное), Redis 7.4 (pub/sub + rate limit + denylist). Файлового хранилища нет в MVP.
- **DevOps**: Docker multi-stage, docker-compose, GitHub Actions, Ruff + mypy + ESLint + Prettier + pre-commit, uv (Python deps), pnpm (JS deps).
- **Тестирование**: pytest + Testcontainers + Schemathesis (backend), Vitest + RTL (frontend), Playwright (e2e collab), отдельный fuzz-слой (раздел 5).
- **Монорепо** на pnpm workspace, чёткое разделение `apps/web`, `apps/api`, `packages/shared`, `infra/`, `docs/`.

С этим стеком переходим к разделу 4 — собственно реализации.