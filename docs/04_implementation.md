# Раздел 4. Реализация клиента и сервера

> Артефакт: описание того, как архитектура из раздела 2 и стек из раздела 3 воплощены в коде.
> Не заменяет сам код — это карта по нему. Цель: за 5 минут найти, где живёт конкретная функциональность.

---

## 4.1. Структура монорепо

```
whiteboard/
├── apps/
│   ├── api/                         # FastAPI монолит
│   │   ├── app/
│   │   │   ├── auth/                # регистрация, JWT, refresh, password reset
│   │   │   ├── boards/              # CRUD досок
│   │   │   ├── members/             # участники, роли, инвайты
│   │   │   ├── realtime/            # WebSocket, Yjs sync v1, pycrdt YDocRoom
│   │   │   ├── shared/              # db, redis, errors, middleware, ratelimit
│   │   │   ├── config.py            # pydantic-settings
│   │   │   ├── main.py              # точка входа FastAPI
│   │   │   └── seed.py              # 5 users / 10 boards / 20-50 фигур
│   │   ├── alembic/
│   │   │   ├── versions/0001_initial.py
│   │   │   └── env.py
│   │   ├── tests/
│   │   │   ├── unit/                # protocol, security — без containers
│   │   │   ├── integration/         # auth, RBAC, WS-RBAC — Testcontainers
│   │   │   └── fuzz/                # Schemathesis + WS-fuzzer
│   │   ├── pyproject.toml
│   │   └── Dockerfile               # multi-stage dev + prod
│   └── web/                         # React SPA
│       ├── src/
│       │   ├── api/                 # ky-клиент с auto-refresh, TanStack Query
│       │   ├── board/               # useBoardSync, useShapes, Toolbar, ShapeRenderer, ColorPicker
│       │   ├── components/          # Header, ProtectedRoute, ErrorState, ThemeToggle
│       │   ├── pages/               # Login, Register, Dashboard, Board, BoardSettings, …
│       │   ├── store/               # auth.ts, theme.ts
│       │   ├── App.tsx / main.tsx
│       │   └── types.ts
│       ├── e2e/                     # Playwright
│       ├── index.html               # с inline no-flash script для темы
│       ├── nginx.conf               # prod-конфиг
│       └── Dockerfile               # build (node) → runtime (nginx)
├── packages/
│   └── shared/                      # Zod-схемы WS, TS-модель Shape
├── infra/docker-compose.yml         # api + web + postgres + redis + mailhog
├── .github/workflows/ci.yml         # lint → tests → fuzz → docker build
├── docs/                            # 7 разделов документации
├── Makefile                         # make up / migrate / seed / test / lint
└── README.md
```

**Почему монорепо**: один пакетный менеджер (`pnpm`), общий `packages/shared` с Zod-схемами WS-событий, единый CI, отсутствие проблемы синхронизации релизов. Альтернатива (два репо) отклонена в разделе 3.7.

---

## 4.2. Backend — состав модулей

| Модуль | Что внутри | Ключевые файлы |
| --- | --- | --- |
| `app.config` | Pydantic-Settings: env → типизированный объект, `lru_cache` | `config.py` |
| `app.shared.db` | SQLAlchemy 2.0 async engine, sessionmaker, FastAPI dep `get_db` (commit/rollback на запрос), naming-convention для Alembic | `shared/db.py` |
| `app.shared.redis` | один Redis-клиент на процесс, lazy init | `shared/redis.py` |
| `app.shared.errors` | иерархия `AppError` → единый JSON-формат `{error: {code, message, details}}`; коды `AUTH_INVALID_CREDENTIALS`, `BOARD_NOT_FOUND`, `BOARD_ACCESS_DENIED`, `RATE_LIMITED` и др. | `shared/errors.py` |
| `app.shared.middleware` | `RequestIdMiddleware` (X-Request-Id в контексте structlog), `SecurityHeadersMiddleware` (`X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, `Permissions-Policy`) | `shared/middleware.py` |
| `app.shared.ratelimit` | token-bucket поверх Redis (`INCR + EXPIRE`), хелпер `client_ip` для X-Forwarded-For | `shared/ratelimit.py` |
| `app.shared.audit` | `AuditLog` ORM + `write_audit()` хелпер. Записываются: login, register, role_changed, invite.created/accepted, board.created/renamed/deleted, ws.forbidden_write | `shared/audit.py` |
| `app.shared.logging` | structlog: JSON в prod, цветной ConsoleRenderer в dev | `shared/logging.py` |
| `app.shared.types` | enum `BoardRole` (`OWNER/EDITOR/VIEWER`) с `at_least()` для сравнения и `can_edit/can_manage_board` свойствами | `shared/types.py` |
| `app.auth` | `security.py` (Argon2id с OWASP параметрами + PyJWT HS256), `service.py` (register, authenticate, rotate_refresh, revoke_all_refresh), `router.py` (REST), `dependencies.py` (`get_current_user`, `get_optional_user`) | `auth/*` |
| `app.boards` | CRUD досок, soft-delete, **антипатерн IDOR-oracle**: на чужую/несуществующую доску всегда `404 BOARD_NOT_FOUND`, не `403` | `boards/service.py:get_with_role` |
| `app.members` | `MembersService` (list/role_change/remove, create_invite/accept_invite), фабрика `require_role(at_least)` для RBAC-dependency, защита от понижения собственной роли владельца | `members/*` |
| `app.realtime` | `protocol.py` (varint + Yjs sync v1 кодеки), `ydoc_room.py` (pycrdt.Doc + snapshot), `registry.py` (cross-instance broadcast через Redis pub/sub), `router.py` (WS endpoint /ws/boards/{id}) | `realtime/*` |

### 4.2.1. Поток на одном REST-запросе (`POST /api/v1/boards`)

```
client → ASGI
  → RequestIdMiddleware (X-Request-Id + structlog bind)
  → SecurityHeadersMiddleware
  → CORSMiddleware
  → /api/v1/boards/* router
    → Depends(get_current_user) — JWT, deny-list, БД-фолбэк
    → BoardsController.create_board
       → BoardsService.create — INSERT board + INSERT board_member(role=OWNER) + audit
    → возврат BoardDTO (ORJSON)
  → exception_handler(AppError) если бросили — единый формат ошибки
```

### 4.2.2. Поток на WebSocket-сообщении (Yjs Update)

```
client → ws.send_bytes(encode_update(payload))
  → board_socket (FastAPI ws endpoint)
    → if not role.can_edit: _close_with_error(1008, WS_FORBIDDEN_WRITE) + audit
    → if len(frame) > 256КиБ: close 1009
    → room.apply_client_frame(frame) — pycrdt.Doc.apply_update + dirty=now()
    → registry.broadcast_local — пушит другим WS в этом процессе
    → registry.publish_remote — Redis publish для других uvicorn-инстансов
    → if room.needs_snapshot: room.persist(db) — UPSERT в board_snapshots
```

---

## 4.3. Модель данных

7 таблиц, миграция `alembic/versions/0001_initial.py`:

| Таблица | Назначение | Особенности |
| --- | --- | --- |
| `users` | аккаунты | email UNIQUE INDEX, `password_hash` Argon2id |
| `boards` | доски | `owner_id → users`, soft-delete (`deleted_at`) |
| `board_members` | членство | составной PK `(board_id, user_id)`, enum `board_role` |
| `board_snapshots` | бинарные снапшоты Y.Doc | `ydoc_state BYTEA`, `version INT` — раз в 30 с UPSERT |
| `board_invites` | инвайты | `token UNIQUE`, `email` опционально, `expires_at`, `used_at` |
| `refresh_tokens` | rotating refresh-токены | хранится только `sha256(token)`, а не сам токен |
| `audit_logs` | observability | `action`, `meta JSONB`, FK с `ON DELETE SET NULL` |

**Фигуры доски в реляционной БД не хранятся** — они живут внутри `Y.Doc` (поле `ydoc_state` в `board_snapshots`). Это сознательный компромисс CRDT-подхода: реляционное представление было бы рассинхронизировано с CRDT-семантикой.

---

## 4.4. Frontend — состав модулей

| Модуль | Что внутри | Ключевые файлы |
| --- | --- | --- |
| `src/api/client.ts` | `ky` instance с auto-refresh на 401 (single-flight через `refreshInFlight`), хелпер `unwrapError` | `api/client.ts` |
| `src/api/queries.ts` | TanStack Query хуки: `useLogin / useRegister / useLogout / useMe / useBoards / useCreateBoard / useRenameBoard / useDeleteBoard / useMembers / useChangeRole / useRemoveMember / useCreateInvite / useAcceptInvite` | `api/queries.ts` |
| `src/store/auth.ts` | Zustand+persist под ключом `wb.auth`. Поля: `user`, `access_token`, `refresh_token` | `store/auth.ts` |
| `src/store/theme.ts` | Zustand+persist под ключом `wb.theme`. `theme: "light"\|"dark"`, дефолт из `prefers-color-scheme`. Функция `applyTheme()` ставит класс `dark` на `<html>` | `store/theme.ts` |
| `src/components/Header.tsx` | хедер с лого, `ThemeToggle`, аватаром, logout | |
| `src/components/ProtectedRoute.tsx` | редирект на `/login` если нет access_token, с `state: {from: location}` | |
| `src/components/ThemeToggle.tsx` | кнопка с `Moon/Sun`, `useEffect → applyTheme(theme)` | |
| `src/pages/Login.tsx / Register.tsx / Profile.tsx` | формы через `react-hook-form`, ошибки сервера через `unwrapError` | |
| `src/pages/Dashboard.tsx` | список досок с ролью, форма создания, удаление (только OWNER) | |
| `src/pages/BoardSettings.tsx` | управление участниками: смена роли, удаление, создание инвайта (с email или открытая ссылка), копирование invite-URL | |
| `src/pages/InviteAccept.tsx` | подхватывает токен из URL, дёргает `POST /boards/invites/accept`, редиректит на доску | |
| `src/pages/Board.tsx` | главная — Stage + Layer (Konva), `Toolbar`, `PresenceCursors`, hotkeys, `applyColor`, `handleClearAll` | |
| `src/board/useBoardSync.ts` | WebSocket к `/ws/boards/{id}?token=…`, Yjs sync protocol через `y-protocols`, реконнект с экспоненциальным backoff (0.5→30 с с джиттером), presence-канал (cursor.moved 30 Hz), IndexedDB-персистанс через `y-indexeddb` | `board/useBoardSync.ts` |
| `src/board/useShapes.ts` | React-обёртка над `Y.Map<string, Y.Map<...>>`. `observeDeep` + `requestAnimationFrame` батчинг для не-падающего FPS. Все мутации в `doc.transact(() => …, "local")` → попадают в Undo и шлются на сервер | `board/useShapes.ts` |
| `src/board/Toolbar.tsx` | 8 инструментов + 3 `ColorPicker` + Undo/Redo + удалить выбранное + очистить лист | |
| `src/board/ColorPicker.tsx` | 16 пресетов, transparent (опционально), `<input type=color>`, закрытие по клику/Esc | |
| `src/board/ShapeRenderer.tsx` | switch по `shape.type` → Rect/Ellipse(в Group)/Line/Arrow/Pen(Line)/Text+Sticker(Group) | |
| `src/board/PresenceCursors.tsx` | Layer с курсорами других пользователей | |
| `src/board/StatusBadge.tsx` | индикатор статуса WS: connecting / connected / reconnecting / closed | |

### 4.4.1. Поток рисования фигуры

```
user mousedown на Stage
  → handleStageMouseDown(e) в Board.tsx
  → if (tool === "select"): только сброс selectedId
  → else: upsert новой фигуры в Y.Map с использованием fillColor/strokeColor/textColor
  → doc.transact(() => Y.Map.set(...), "local")
    → triggers doc.on("update", ...) с origin="local"
    → useBoardSync.updateHandler — кодирует фрейм Update, ws.send(bytes)

user mousemove
  → sync.sendCursor(x, y) — throttle 30 Hz, ws.send(text "cursor.moved")
  → update(drawingRef.current.id, {w, h, ...}) — снова transact "local" + ws.send

server: room.apply_client_frame → broadcast_local + publish_remote
  → другой клиент: ws.onmessage(binary) → syncProtocol.readSyncMessage(doc, ws)
    → applyUpdate(doc, payload, ws) — origin=ws, не зацикливаемся
    → observeDeep → setSnapshot → React re-render → новый Konva paint
```

---

## 4.5. Безопасность — что реализовано

- **Argon2id** (memory=64 MiB, t=3, p=2) для хеша паролей.
- **JWT access (15 мин) + opaque refresh (14 дней)**. Refresh хранится в `refresh_tokens.token_hash = sha256(token)`. Ротация: при `POST /auth/refresh` старый помечается `revoked_at`, выдаётся новый.
- **RBAC двух уровней**:
  - REST через dependency `require_role(BoardRole.X)` (см. `members/dependencies.py`).
  - WS через явную проверку `role.can_edit` перед `apply_client_frame`; нарушение → close 1008 + `audit_logs(action="ws.forbidden_write")`.
- **IDOR-oracle защищён**: на чужую/несуществующую доску всегда `404 BOARD_NOT_FOUND`. Тест в `tests/integration/test_rbac.py::test_idor_other_users_board_returns_404`.
- **Rate limit**:
  - login/register: 10 на IP/мин (через `check_rate_limit`).
  - WS: 200 сообщений/сек на соединение (token-bucket в памяти процесса).
- **Лимит фрейма WS**: 256 КиБ → close 1009.
- **Idle timeout WS**: 90 с без сообщений → close 1001.
- **CORS** whitelist (по `ALLOWED_ORIGINS`), не `*`.
- **Security headers**: `X-Content-Type-Options nosniff`, `X-Frame-Options DENY`, `Referrer-Policy strict-origin-when-cross-origin`, `Permissions-Policy: geolocation=(), camera=(), microphone=()`.
- **TLS**: в проде через Yandex Certificate Manager + Application Load Balancer (см. раздел 7).

### Тестовое покрытие безопасности

`apps/api/tests/integration/test_rbac.py` (9 сценариев) и `test_ws_rbac.py` (2 сценария):
- аноним не может ничего (`401 UNAUTHORIZED`);
- VIEWER не может изменять/удалять/менять роли (`403 BOARD_ACCESS_DENIED`);
- IDOR на доске → `404 BOARD_NOT_FOUND`, не `403`;
- инвайт с `email != actor.email` → `403`;
- невалидный enum роли → `422 VALIDATION_FAILED`;
- виновер шлёт CRDT update → close `1008` + audit.

---

## 4.6. Команды разработки

```bash
# поднять всё
make up
make migrate
make seed

# работа с кодом
make lint                 # ruff + mypy + eslint
make format               # ruff format + prettier
make test                 # все тесты
make test-fuzz            # Schemathesis + WS-fuzzer
make api-shell            # bash в контейнере api
make logs                 # follow api logs
make migrate-create m="add_xxx"
make downgrade
make clean                # удалить контейнеры, тома, кэши
```

---

## 4.7. Что **не** реализовано (явно)

- E2E-encryption — сервер видит фигуры. Сознательное упрощение.
- Загрузка изображений и медиа — нет.
- Transform handles (resize/rotate hover) — есть только drag и удаление.
- Группировка/копирование/экспорт.
- Native-mobile приложения — только веб (touch события в браузере поддерживаются).
- Полный stateful-фаззинг Schemathesis (links в OpenAPI не описаны).
- Atheris/AFL++ coverage-guided fuzzing — в roadmap.

---

## 4.8. Резюме раздела

- **Backend** — 50 файлов Python, ~2100 строк: 4 доменных модуля (auth/boards/members/realtime) + shared + миграции/сид/тесты.
- **Frontend** — 32 файла TS/TSX, ~1500 строк: api-слой + 4 стора (auth/theme + 2 в TanStack Query cache) + 7 страниц + 9 board-компонентов.
- **Shared** — Zod-схемы WS и TS-типы Shape (`packages/shared`).
- **Тесты** — 19 unit + интеграционные RBAC + 2 fuzz-набора (REST + WS).
- **Безопасность** — Argon2id, JWT rotation, RBAC на REST и WS, IDOR-oracle защита, rate limit, лимиты фрейма.

Раздел 5 описывает фаззинг, раздел 6 — Docker/Git/README, раздел 7 — деплой в Yandex Cloud.
