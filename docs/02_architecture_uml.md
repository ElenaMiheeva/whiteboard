# Раздел 2. Клиент-серверная архитектура и UML

> Артефакт: архитектурное описание системы. Опирается на FR/NFR из раздела 1 и обосновывает выбор архитектурного стиля, компоновку компонентов, протокол реал-тайм-обмена и доменную модель.

---

## 2.1. Выбор архитектурного стиля

### 2.1.1. Уровень декомпозиции: модульный монолит

Рассмотрены три варианта:

| Вариант | За | Против | Вердикт |
| --- | --- | --- | --- |
| **Монолит «один файл»** | Минимум boilerplate, всё в одном процессе | Невозможно поддерживать > 2-3к строк, нет границ модулей, тестируется тяжело | ❌ Отброшен — даже учебный проект перерастёт |
| **Модульный монолит** (выбран) | Один процесс, чёткие модули (`auth`, `boards`, `realtime`, `members`), общие миграции, простой деплой | Все модули скейлятся вместе; нельзя изолированно перезапустить realtime | ✅ Лучший компромисс для команды из 1 человека и NFR ≤ 20 пользователей на доску |
| **Микросервисы** (auth-service / boards-service / realtime-service / gateway) | Независимое масштабирование realtime, изоляция отказов | Distributed monolith antipattern почти неизбежен; нужна сервисная сеть, отдельные миграции, токен-распространение, dev-окружение становится тяжёлым | ❌ Отброшен — overkill для FR/NFR из раздела 1 |

**Решение.** Модульный монолит на FastAPI: `app/auth`, `app/boards`, `app/members`, `app/shapes`, `app/realtime`. Сборка одного образа `api:latest`, один `uvicorn`-процесс на инстанс, горизонтальное масштабирование через Redis pub/sub (для широковещания между инстансами).

### 2.1.2. Транспорт и стиль API

| Сценарий | Выбранный транспорт | Почему |
| --- | --- | --- |
| CRUD досок, аутентификация, управление участниками | **REST + JSON** (документация — OpenAPI 3.1, авто из FastAPI) | Stateless, кэшируется, легко тестируется, удобен для CI и Schemathesis-фаззинга |
| Real-time правки фигур, presence, курсоры | **WebSocket** (бинарный фрейм для CRDT-обновлений Yjs, JSON-фрейм для presence) | Persistent bi-directional, минимальный overhead на сообщение по сравнению с long-polling/SSE; SSE отброшен — он одностороннее (server→client) |
| Восстановление сессии | REST `POST /auth/refresh` | Refresh токен в HttpOnly cookie, access — в заголовке |

Альтернативы и почему отвергнуты:
- **gRPC-Web** — даёт строгие схемы, но нет нативной поддержки в браузере без прокси (Envoy), а схема сообщений Yjs всё равно бинарная и не вписывается в proto.
- **GraphQL** — хорош для богатых запросов, но избыточен для CRUD из 5 ресурсов; subscription поверх WS — тот же WebSocket, но со своим стеком.
- **WebTransport / HTTP/3** — современнее, но Safari ещё не поддерживает.

### 2.1.3. Стратегия синхронизации: CRDT (Yjs)

Сравнение с альтернативой принимается на вход из раздела 1.2 и фиксируется здесь как архитектурное решение (ADR-001).

| Свойство | **CRDT (Yjs)** — выбран | **Operational Transformation (OT)** — отвергнут | **Authoritative server + last-writer-wins** — отвергнут |
| --- | --- | --- | --- |
| Корректность слияния | Математически доказанная сходимость (strong eventual consistency) | Корректность зависит от транспонирующих функций; ошибки исторически в Google Wave | Простой, но теряет правки |
| Offline-поддержка | Из коробки (y-indexeddb) | Сложно, нужен сервер для трансформаций | Отсутствует |
| Серверная сложность | Низкая: сервер просто пересылает CRDT-апдейты и периодически сериализует Y.Doc | Высокая: нужно реализовать алгоритм OT для каждого типа операций | Низкая, но потеря данных |
| Трафик | Дельта-обновления, эффективно сжимаются | Аналогично | Возможно избыточно |
| Зрелость экосистемы | Активная, продакшн в Atlassian, Tldraw (ранее), Affine, Sana | Преимущественно Google internal | — |

**Решение.** Используем Yjs на клиенте + `pycrdt` (Rust-биндинг к `yrs`) на сервере. Сервер — **persistence-aware relay**: принимает бинарные апдейты, применяет их к в-памяти `YDoc`, ретранслирует другим клиентам комнаты, периодически сериализует снапшот в Postgres и при первом подключении в комнату гидратирует `YDoc` из снапшота.

---

## 2.2. UML-диаграммы

Все диаграммы — Mermaid. Их можно рендерить в GitHub/GitLab напрямую, в VS Code (расширение Mermaid Preview), либо экспортировать в `.svg` через `mermaid-cli`.

### 2.2.1. Use Case диаграмма

```mermaid
flowchart LR
    subgraph Actors
        Guest((Гость))
        User((Пользователь))
        Owner((Владелец доски))
        Editor((Редактор))
        Viewer((Наблюдатель))
        Admin((Системный<br/>администратор))
    end

    subgraph System["Whiteboard System"]
        UC1["Зарегистрироваться"]
        UC2["Войти / выйти"]
        UC3["Сбросить пароль"]
        UC4["Создать доску"]
        UC5["Переименовать / удалить доску"]
        UC6["Открыть доску"]
        UC7["Рисовать / редактировать фигуры"]
        UC8["Видеть курсоры участников"]
        UC9["Пригласить участника"]
        UC10["Изменить роль участника"]
        UC11["Просматривать доску<br/>(read-only)"]
        UC12["Просмотреть аудит-лог /<br/>метрики"]
    end

    Guest --> UC1
    Guest --> UC2
    Guest --> UC3
    User --> UC4
    User --> UC6
    Owner --> UC5
    Owner --> UC9
    Owner --> UC10
    Editor --> UC7
    Editor --> UC8
    Viewer --> UC11
    Viewer --> UC8
    Admin --> UC12

    UC4 -.->|extends| UC6
    UC9 -.->|includes| UC10
```

Замечания:
- Роли `Owner / Editor / Viewer` — это **роли в контексте конкретной доски**, не глобальные. Один пользователь может быть Owner на доске A и Viewer на доске B.
- `Admin` — служебная роль для observability/health, не управляет содержанием досок.

### 2.2.2. Component diagram

```mermaid
flowchart TB
    subgraph Browser["Клиент (браузер)"]
        SPA["React SPA<br/>(Vite + TS)"]
        Canvas["Canvas-движок<br/>(Konva.js)"]
        YjsClient["Yjs YDoc<br/>+ y-indexeddb"]
        WSClient["y-websocket client"]
        SPA --> Canvas
        SPA --> YjsClient
        YjsClient --> WSClient
        Canvas --> YjsClient
    end

    subgraph Edge["Edge / CDN"]
        CDN["Static hosting<br/>(SPA bundle)<br/>Yandex Object Storage + Cloud CDN"]
    end

    subgraph Backend["Backend (FastAPI монолит)"]
        REST["REST API<br/>auth / users / boards /<br/>members / shapes"]
        WS["WebSocket endpoint<br/>/ws/boards/{id}"]
        AuthMod["Модуль auth<br/>JWT, Argon2"]
        BoardsMod["Модуль boards"]
        MembersMod["Модуль members<br/>(RBAC)"]
        RTMod["Модуль realtime<br/>pycrdt YDoc registry"]
        Repo["Repositories<br/>SQLAlchemy 2.0"]
        REST --> AuthMod
        REST --> BoardsMod
        REST --> MembersMod
        WS --> RTMod
        WS --> AuthMod
        AuthMod --> Repo
        BoardsMod --> Repo
        MembersMod --> Repo
        RTMod --> Repo
    end

    subgraph Data["Хранилища"]
        PG[("PostgreSQL<br/>users, boards,<br/>members, snapshots")]
        Redis[("Redis<br/>pub/sub, rate limit,<br/>refresh-token deny list")]
    end

    SPA -- "HTTPS / REST" --> CDN
    CDN -. "static assets" .-> Browser
    SPA -- "HTTPS / REST" --> REST
    WSClient == "WSS / binary" ==> WS
    Repo --> PG
    RTMod -- "broadcast cross-instance" --> Redis
    AuthMod -- "rate limit / deny list" --> Redis

    classDef store fill:#fff7e6,stroke:#d48806;
    class PG,Redis store;
```

Поток данных коротко:
1. Браузер тянет статику SPA с CDN.
2. SPA через REST логинится, получает JWT и список досок.
3. Открыв доску, SPA устанавливает WSS-соединение к `/ws/boards/{id}` с access-токеном в первом фрейме (или query-параметре).
4. Бэкенд проверяет роль, вытаскивает/создаёт `YDoc` для доски, регистрирует клиента в комнате.
5. Yjs-апдейты летят бинарно в обе стороны; пресенс-сообщения — JSON.
6. При нескольких инстансах api сообщения комнаты транслируются через Redis pub/sub.

### 2.2.3. Sequence diagram — «два пользователя рисуют одну фигуру»

Сценарий: пользователь **A** рисует прямоугольник, пользователь **B** в эту же миллисекунду перетаскивает другой прямоугольник. Покажем оба пути от события мыши до отрисовки у соседа.

```mermaid
sequenceDiagram
    autonumber
    participant UA as Браузер A
    participant CA as Canvas/Yjs A
    participant API as FastAPI WS handler
    participant Y as YDoc (server)
    participant DB as Postgres
    participant CB as Canvas/Yjs B
    participant UB as Браузер B

    Note over UA,UB: Connect: A уже на доске, B только подключается

    UB->>API: WSS upgrade /ws/boards/42?token=…
    API->>API: authn + RBAC (BoardMember.role ≥ VIEWER)
    API->>Y: get_or_load(42) — гидратирует из BOARD_SNAPSHOT
    API->>CB: text {type:"welcome", role, snapshot_version}
    API->>CB: binary SyncStep2 (полный стейт сервера)
    CB->>CB: doc.apply_update(state) — B видит все фигуры
    API->>CB: binary SyncStep1(sv=empty)
    CB->>API: binary SyncStep2 (offline-edits из IndexedDB, если есть)
    API->>Y: doc.apply_update — мерж
    API->>CA: broadcast Update (если B принёс что-то новое)

    Note over UA,UB: Дальше — обычные апдейты

    UA->>CA: mousedown — создать rect
    CA->>CA: Y.Map "shape:uuid1" = {x,y,w,h,…}
    CA-->>UA: оптимистичная отрисовка (0 мс)
    CA->>API: WS binary Update
    API->>Y: doc.apply_update(update_A)

    par Параллельно B двигает rect2
        UB->>CB: drag — Y.Map "shape:uuid2".x = newX
        CB-->>UB: оптимистичная отрисовка
        CB->>API: WS binary Update
        API->>Y: doc.apply_update(update_B)
    end

    API->>CB: broadcast Update_A (через Redis pub/sub между инстансами)
    CB->>CB: doc.apply_update(update_A)
    CB-->>UB: rect появляется (≤ 200 мс)

    API->>CA: broadcast Update_B
    CA->>CA: doc.apply_update(update_B)
    CA-->>UA: rect2 переезжает (≤ 200 мс)

    Note over API,DB: Каждые 30 секунд (или при unload последнего клиента)
    API->>Y: encode_state_as_update()
    API->>DB: UPSERT board_snapshots(board_id, ydoc_state, version)

    Note over UA,UB: Параллельный поток presence (низкоприоритетный канал)
    UA->>API: WS json {"type":"cursor.moved","x":120,"y":340}
    API->>CB: broadcast text presence.cursor
    CB-->>UB: курсор A перерисован
```

Ключевые свойства, которые иллюстрирует диаграмма:
- **Optimistic UI**: шаги 3 и 9 — клиент рисует ДО подтверждения сервером.
- **Сервер не блокирует**: `apply_update` коммутативен; порядок прихода `update_A` и `update_B` неважен — итог одинаков на всех клиентах.
- **Snapshotting асинхронный** (шаги 18–20): не лежит на критическом пути latency.
- **Presence отделён** (шаги 21–24): не проходит через CRDT, не пишется в БД.

### 2.2.4. Deployment diagram

Целевая платформа — **Yandex Cloud** (обоснование в разделе 7). Почему Yandex Cloud: единый управляемый стек (Compute, Managed PostgreSQL, Managed Redis, Object Storage, CDN, ALB, Container Registry, Certificate Manager) с грантом на старт; нативная поддержка WebSocket в Application Load Balancer; российский IaaS, что для академического проекта снимает вопросы с оплатой и юрисдикцией данных. Альтернативы — **Selectel** (дешевле VPS, но меньше managed-сервисов и хуже автоматизация деплоя), **VK Cloud** (сопоставим, но менее зрелое API), **AWS/GCP** (вне фокуса), **Fly.io / Railway** (PaaS, проще, но не Yandex).

```mermaid
flowchart TB
    subgraph Internet["Public Internet"]
        Client["Browser (user)"]
    end

    subgraph YC["Yandex Cloud (zone: ru-central1-a + b)"]
        subgraph Edge["Сетевой периметр"]
            ALB["Application Load Balancer<br/>(TLS termination, WS upgrade)"]
            CertMgr["Certificate Manager<br/>(Let's Encrypt managed)"]
            DNS["Cloud DNS<br/>(api.example.ru,<br/>app.example.ru)"]
        end

        subgraph Compute["Compute Cloud — instance group"]
            VM1["VM #1 (b3-c2-m4)<br/>docker: api + nginx"]
            VM2["VM #2 (b3-c2-m4)<br/>docker: api + nginx"]
        end

        subgraph PgCluster["Managed Service for PostgreSQL"]
            PgPrimary[("PG 16 — master<br/>zone A")]
            PgReplica[("PG 16 — replica<br/>zone B")]
            PgPrimary -.WAL repl.-> PgReplica
        end

        subgraph RedisCluster["Managed Service for Redis"]
            R[("Redis 7<br/>1 shard, 1 replica")]
        end

        subgraph Storage["Object Storage + Cloud CDN"]
            Bucket[("S3 bucket:<br/>web-spa-prod<br/>(static website hosting)")]
            CDN["Cloud CDN edge<br/>(geo-распределение)"]
            Bucket --> CDN
        end

        subgraph Registry["Container Registry"]
            CR["cr.yandex/<reg-id>/api:tag"]
        end

        ALB -- "HTTPS / WSS" --> VM1
        ALB -- "HTTPS / WSS" --> VM2
        CertMgr -. "TLS cert" .-> ALB
        DNS -. "A / AAAA" .-> ALB
        DNS -. "CNAME" .-> CDN

        VM1 -- "asyncpg (TLS)" --> PgPrimary
        VM2 -- "asyncpg (TLS)" --> PgPrimary
        VM1 -- "redis-py (TLS)" --> R
        VM2 -- "redis-py (TLS)" --> R

        VM1 -- "docker pull" --> CR
        VM2 -- "docker pull" --> CR
    end

    subgraph Sentry["Sentry.io (внешний)"]
        Errors["error tracking"]
    end

    Client -- "HTTPS" --> CDN
    Client -- "HTTPS / WSS" --> ALB
    VM1 -- "events" --> Errors
    VM2 -- "events" --> Errors
    CDN -- "errors (browser SDK)" --> Errors

    classDef compute fill:#e6f7ff,stroke:#1890ff;
    classDef store fill:#fff7e6,stroke:#d48806;
    classDef edge fill:#f6ffed,stroke:#52c41a;
    class VM1,VM2,ALB compute;
    class PgPrimary,PgReplica,R,Bucket,CR store;
    class CDN,DNS,CertMgr edge;
```

Замечания по топологии:
- **2 VM в Compute Cloud в разных зонах доступности (`ru-central1-a`, `ru-central1-b`)** — достаточно для горизонтального масштабирования и zero-downtime rolling-restart. Управление — через **Instance Group** с health-check'ом ALB. Cross-instance broadcast CRDT-апдейтов идёт через Redis pub/sub (канал `board:{id}:updates`).
- **Application Load Balancer** — поддерживает HTTP/2 и WebSocket upgrade, TLS-терминация, sticky sessions по cookie (включаем по `boardId`-cookie, чтобы один клиент попадал на тот же VM в течение сессии — снижает накладные расходы на pub/sub, но не критично для корректности).
- **Managed Service for PostgreSQL** — кластер из master + replica в разных зонах, автоматические бэкапы (Yandex держит 7-дневное PITR), TLS обязателен для подключения. RPO ≤ 5 мин из NFR обеспечивается комбинацией WAL + снапшоты Y.Doc каждые 30 с.
- **Managed Service for Redis** — single shard с одним реплика-узлом для HA; используется для pub/sub, rate limit token bucket, refresh-token denylist.
- **Object Storage + Cloud CDN** для статики SPA — bucket в режиме static website hosting, доступ по HTTPS через CDN-эндпоинт; кэш до 1 года с busting через хэш в имени файла.
- **Container Registry** — приватный реестр Docker-образов; CI пушит сюда `api:<git-sha>`, VM тянет.
- **Certificate Manager** — managed Let's Encrypt, автоматическое обновление, привязка к ALB.
- **Sentry.io** — внешний сервис (free tier ≈ 5к событий/мес); хранит только error stack-traces, не пользовательские данные.

Бюджетный вариант для академической демонстрации (если 2 VM + Managed PG + Managed Redis превышают грант): одна VM `b3-c2-m4` с docker-compose, в котором поднимаются api + Postgres + Redis локально, и Object Storage только под статику. Деградирует HA и масштаб, но удовлетворяет учебным NFR на одну доску с ≤ 5 пользователями.

### 2.2.5. Class / ER диаграмма доменной модели

ER-диаграмма (Mermaid `erDiagram`):

```mermaid
erDiagram
    USER ||--o{ BOARD : "owns"
    USER ||--o{ BOARD_MEMBER : "is member of"
    BOARD ||--o{ BOARD_MEMBER : "has"
    BOARD ||--|| BOARD_SNAPSHOT : "has latest"
    BOARD ||--o{ BOARD_INVITE : "issues"
    USER ||--o{ REFRESH_TOKEN : "owns"
    USER ||--o{ AUDIT_LOG : "produces"

    USER {
        uuid id PK
        string email UK
        string password_hash
        string display_name
        timestamptz created_at
        timestamptz updated_at
    }

    BOARD {
        uuid id PK
        uuid owner_id FK
        string title
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    BOARD_MEMBER {
        uuid board_id PK_FK
        uuid user_id PK_FK
        enum role "OWNER|EDITOR|VIEWER"
        timestamptz joined_at
    }

    BOARD_SNAPSHOT {
        uuid board_id PK_FK
        bytea ydoc_state "Y.encodeStateAsUpdate"
        int version
        timestamptz updated_at
    }

    BOARD_INVITE {
        uuid id PK
        uuid board_id FK
        enum role "EDITOR|VIEWER"
        string token UK
        string email "nullable"
        timestamptz expires_at
        timestamptz used_at "nullable"
    }

    REFRESH_TOKEN {
        uuid id PK
        uuid user_id FK
        string token_hash UK
        timestamptz expires_at
        timestamptz revoked_at "nullable"
    }

    AUDIT_LOG {
        uuid id PK
        uuid user_id FK
        string action
        jsonb meta
        timestamptz created_at
    }
```

Замечания по модели:

| Решение | Обоснование |
| --- | --- |
| **Нет таблицы `SHAPES`** | Фигуры живут внутри `Y.Doc` доски как `Y.Map`. На сервере мы их не реляционно нормализуем — это несовместимо с CRDT-семантикой. История правок восстановима из `BOARD_SNAPSHOT` + (опционально) лога апдейтов |
| **`BOARD_SNAPSHOT` как `bytea`** | Yjs сериализует состояние в компактный бинарный формат (десятки КБ для типичной доски). JSONB неэффективен; отдельная S3 — overkill на старте |
| **`role` как enum, не отдельная таблица ролей** | Ролей фиксированно 3, динамики нет; enum дешевле и не требует JOIN |
| **`REFRESH_TOKEN` хранит `token_hash`, не сам токен** | На случай дампа БД. Сравнение через `secrets.compare_digest(sha256(...), stored_hash)` |
| **Soft delete на `BOARD` (`deleted_at`)** | UX: «корзина», возможность восстановления; запросы добавляют `WHERE deleted_at IS NULL` |
| **`AUDIT_LOG`** | Минимально: вход, смена роли, удаление доски. Для observability и для расследования R-3 (IDOR) из раздела 1 |

Класс-диаграмма серверного слоя (упрощённая — показывает разделение controller/service/repository):

```mermaid
classDiagram
    class BoardController {
        +list_boards(user) BoardDTO[]
        +create_board(user, dto) BoardDTO
        +rename_board(user, id, dto) BoardDTO
        +delete_board(user, id) void
    }

    class BoardService {
        -repo: BoardRepository
        -members: MemberService
        +list_for_user(user_id) Board[]
        +create(owner_id, title) Board
        +rename(actor, board_id, title) Board
        +delete(actor, board_id) void
    }

    class BoardRepository {
        +get_by_id(id) Board?
        +get_for_user(user_id) Board[]
        +insert(board) Board
        +update(board) Board
        +soft_delete(id) void
    }

    class MemberService {
        +require_role(user_id, board_id, role) void
        +invite(actor, board_id, role, email) Invite
        +change_role(actor, board_id, target_id, role) void
    }

    class WebSocketHandler {
        -registry: YDocRegistry
        -auth: AuthService
        -members: MemberService
        +on_connect(ws, board_id, token) void
        +on_message(ws, frame) void
        +on_disconnect(ws) void
    }

    class YDocRegistry {
        -docs: dict[board_id, YDocRoom]
        +get_or_load(board_id) YDocRoom
        +flush_idle(threshold) void
    }

    class YDocRoom {
        -ydoc: pycrdt.Doc
        -clients: set[WebSocket]
        -dirty_since: datetime?
        +apply(update) bytes
        +broadcast(update, exclude) void
        +snapshot() bytes
    }

    BoardController --> BoardService
    BoardService --> BoardRepository
    BoardService --> MemberService
    WebSocketHandler --> YDocRegistry
    WebSocketHandler --> MemberService
    YDocRegistry --> YDocRoom
```

---

## 2.3. WebSocket-протокол

### 2.3.1. Подключение

```
GET wss://api.example.com/ws/boards/{board_id}?token={access_jwt}
```

Альтернатива — токен в первом фрейме после connect. Выбран query-параметр + проверка origin, потому что `Sec-WebSocket-Protocol` не поддерживает заголовок `Authorization` без танца с subprotocols.

При connect сервер:
1. Валидирует `access_jwt` (подпись, exp, нет в deny-list Redis).
2. Достаёт `user_id` из claims.
3. Проверяет `BOARD_MEMBER(board_id, user_id)`:
   - нет записи — `1008 Policy Violation`, close.
   - есть — определяет роль.
4. `YDocRegistry.get_or_load(board_id)`:
   - если в памяти нет — гидратирует из `BOARD_SNAPSHOT`.
5. Шлёт клиенту три фрейма подряд:
   - `welcome` (text/JSON) — `{user_id, role, peers, snapshot_version}`.
   - `SyncStep2` (binary) — полный серверный стейт. Клиент мгновенно отрисовывает доску.
   - `SyncStep1(state_vector=empty)` (binary) — просим клиента ответить дельтой (актуально, если у клиента в IndexedDB есть offline-edits, которые сервер ещё не знает).

> Эта последовательность — комбинация двух стандартных хендшейков Yjs sync v1. Если бы шёл только `SyncStep1`, новый клиент с пустым локальным стейтом не получил бы серверные данные до собственной отправки. Если бы шёл только `SyncStep2`, клиентские offline-edits никогда бы не доехали.

### 2.3.2. Типы фреймов

Используются **два формата фреймов** по WebSocket opcode:

| Opcode | Формат | Назначение |
| --- | --- | --- |
| `0x2` (binary) | Yjs sync protocol v1 (`y-protocols/sync`) | CRDT-апдейты документа: создание/правка/удаление фигур |
| `0x1` (text)   | JSON                                       | Контрольные сообщения: presence, awareness, ack, ошибки |

Это **стандартный y-websocket layout**: бинарь — для документа, JSON — для управляющего канала. Это упрощает интероп с готовыми клиентскими библиотеками `y-websocket` и `y-protocols`.

### 2.3.3. JSON-сообщения (control channel)

Все сообщения — `{"type": "...", "payload": {...}}`. Валидируются Pydantic-схемой на входе.

**Server → client:**

| `type` | Когда отправляется | Payload |
| --- | --- | --- |
| `welcome` | сразу после успешного connect | `{ user: {id, name}, role: "EDITOR", peers: [{id,name,color}], snapshot_version: 42 }` |
| `presence.join` | другой клиент подключился к этой же доске | `{ user_id, name, color }` |
| `presence.leave` | клиент отключился | `{ user_id }` |
| `presence.cursor` | другой клиент двигает курсор | `{ user_id, x, y }` (координаты в логических единицах сцены, не пикселях) |
| `role.changed` | владелец сменил роль текущего пользователя | `{ new_role: "VIEWER" }` — клиент обязан перейти в read-only |
| `error` | любая обработанная ошибка | `{ code: "RATE_LIMIT" \| "INVALID_FRAME" \| ..., message }` |

**Client → server:**

| `type` | Назначение | Payload |
| --- | --- | --- |
| `cursor.moved` | сообщить позицию курсора (макс. 30/sec, throttled) | `{ x, y }` |
| `awareness.set` | установить selection / instrument для других участников | `{ selection: [shape_id], tool: "pen" }` |
| `ping` | keepalive | `{}` |

### 2.3.4. Бинарные сообщения (CRDT канал)

Используется **Yjs sync protocol v1** (см. `y-protocols`). Каждый бинарный фрейм начинается с varint message type:

| Тип | Семантика |
| --- | --- |
| `0` SyncStep1 | клиент отправляет state vector → сервер отвечает diff'ом |
| `1` SyncStep2 | ответ на SyncStep1: бинарный update со всеми пропущенными изменениями |
| `2` Update    | спонтанный update от любой стороны: применяется и ретранслируется |

Серверная сторона на Python:
```python
from pycrdt import Doc

ydoc = Doc()
# при получении update от клиента:
ydoc.apply_update(payload)        # применяем
update_to_broadcast = payload      # пересылаем как есть
```

### 2.3.5. Авторизация WS-сообщений

Каждое **изменяющее** сообщение валидируется по роли подключения:

| Роль          | binary (CRDT update) | `cursor.moved` | `awareness.set` |
| ---           | --- | --- | --- |
| `OWNER`       | ✅ | ✅ | ✅ |
| `EDITOR`      | ✅ | ✅ | ✅ |
| `VIEWER`      | ❌ → close 1008 | ✅ | ✅ |
| (нет членства) | соединение не открыто |  |  |

При попытке VIEWER отправить CRDT update сервер закрывает соединение с кодом `1008 Policy Violation` и логирует событие в `AUDIT_LOG`. Клиент при close 1008 перезагружает доску в read-only режиме.

### 2.3.6. Разрешение конфликтов и идемпотентность

Конфликты разрешаются на уровне **CRDT-семантики Yjs**:

| Класс конфликта | Поведение |
| --- | --- |
| Двое меняют разные атрибуты одной фигуры (`x` и `fill`) | Оба изменения применяются, результат — фигура с новыми `x` и `fill` |
| Двое меняют один атрибут (двое тащат `x`) | Last-writer-wins по lamport-таймстемпу YJS. UX: фигура «дрожит», пока один из участников не отпустит |
| Один удаляет, другой правит | Удаление выигрывает (Y.Map.delete семантически сильнее) |
| Двое создают фигуру с одним именем | Невозможно: id фигуры — UUIDv4, генерится клиентом |

**Идемпотентность.** CRDT-апдейты Yjs **естественно идемпотентны**: повторное применение одного и того же `update` не меняет состояние. Это критично для R-2 (сетевые разрывы): клиент может безопасно переотправить очередь оффлайн-апдейтов после reconnect.

REST-эндпоинты, которые могут быть повторены (создание доски, инвайт), принимают опциональный заголовок `Idempotency-Key`; сервер хранит результат в Redis с TTL 24 часа и возвращает закешированный ответ при повторе.

### 2.3.7. Обратное давление и лимиты

| Параметр | Значение | Примечание |
| --- | --- | --- |
| Макс. размер одного фрейма | 256 КиБ | Защита от R-7 (мусорные payload) |
| Макс. сообщений/сек на соединение | 200 | Token bucket в Redis |
| Макс. размер `Y.Doc` снапшота | 5 МиБ | Софт-лимит, при превышении владелец получает предупреждение |
| Idle timeout | 90 с без `ping` | Закрытие 1001 |
| Reconnect backoff (клиент) | 0.5 с → 1 → 2 → 5 → 10 → 30 (max) | Экспоненциальный с джиттером |

---

## 2.4. Резюме раздела

- **Стиль**: модульный монолит на FastAPI, REST для CRUD + WebSocket для real-time, CRDT (Yjs ↔ pycrdt) для слияния правок.
- **Альтернативы рассмотрены**: микросервисы (overkill), OT (сложнее без выгод), authoritative server (теряет правки и offline).
- **UML-набор**: Use Case (4 актора, 12 кейсов), Component (клиент / FastAPI / Postgres / Redis / CDN), Sequence (две одновременные правки + snapshot + presence), Deployment (Yandex Cloud: Compute Cloud × 2 за ALB + Managed PostgreSQL + Managed Redis + Object Storage + Cloud CDN + Container Registry + Sentry), ER (7 таблиц без `SHAPES` — фигуры в Y.Doc), Class (controller/service/repository + WS handler/registry/room).
- **Протокол WS**: бинарь для CRDT (Yjs sync protocol v1), JSON для presence/control, RBAC на уровне сообщения, лимиты для защиты от мусора.
- **Готово для реализации**: эта архитектура и диаграммы напрямую задают модули FastAPI-приложения и схему БД для Alembic.

Раздел 3 фиксирует конкретные библиотеки, версии и конфигурации, которые реализуют эту архитектуру.