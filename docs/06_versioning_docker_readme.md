# Раздел 6. Контроль версий, Docker и README

> Артефакт: договорённости по работе с Git, шаблоны Dockerfile, документация репозитория.

> **Связанные документы**: подробное описание реализации — [docs/04_implementation.md](04_implementation.md);
> CI/CD для деплоя — [docs/07_deployment.md](07_deployment.md).

---

## 6.1. Контроль версий

### 6.1.1. Стратегия ветвления — Trunk-based с короткими feature-ветками

| Решение | Что | Почему |
| --- | --- | --- |
| Защищённая `main` | прямой push запрещён, force-push запрещён, требуются 1 review + зелёный CI | главный инвариант: `main` всегда деплоится в прод |
| Feature-ветки | `feat/<slug>`, `fix/<slug>`, `chore/<slug>`, `docs/<slug>`, `refactor/<slug>` | короткие, до 1-2 дней, мерджатся в `main` через PR (squash-merge) |
| Релизные теги | `v0.1.0`, `v0.2.0` … (SemVer) | Триггер `deploy-api.yml` и `deploy-web.yml` в CI |
| Hotfix | `hotfix/<slug>` от тега релиза, мерджится и в `main`, и в актуальный релизный тег | редко, для прод-инцидентов |

GitFlow с двумя долгоживущими ветками отвергнут — для команды из 1 человека overkill, и Trunk-based проще держать в зелёном состоянии.

### 6.1.2. Conventional Commits

Все коммиты проходят `commitlint` через pre-commit hook (см. `.pre-commit-config.yaml`). Формат:

```
<type>(<scope>): <subject>

<body>

<footer>
```

Допустимые `type`: `feat`, `fix`, `chore`, `refactor`, `docs`, `test`, `perf`, `style`, `build`, `ci`, `revert`.

Примеры:
```
feat(auth): add refresh-token rotation
fix(realtime): reject oversized binary frames with 1009
chore(deps): bump pycrdt to 0.9.13
docs(readme): add Yandex Cloud deploy steps
```

История коммитов кормит `release-please` или ручной `git log` для CHANGELOG. Squash-merge гарантирует, что в `main` живут только осмысленные сообщения.

### 6.1.3. Защищённая `main` и required checks

Настройка GitHub (выполняется один раз при создании репо):

```
Settings → Branches → Add rule → main:
  ☑ Require a pull request before merging
    ☑ Require approvals: 1
  ☑ Require status checks to pass before merging
    ☑ Require branches to be up to date before merging
    Status checks: api-lint, api-tests, fuzz, web-lint-test
  ☑ Require conversation resolution before merging
  ☑ Require signed commits (опционально, для prod)
  ☑ Restrict who can push (никто, force-push запрещён)
```

### 6.1.4. CODEOWNERS, Dependabot

- `.github/CODEOWNERS` — на учебном проекте `* @owner` для авторев и нотификаций.
- `.github/dependabot.yml` — еженедельные обновления Python (`uv`/pip), npm (pnpm) и `github-actions`.

### 6.1.5. Шаблоны PR / Issue

- `.github/PULL_REQUEST_TEMPLATE.md` — чек-лист (тесты, миграции, миграции БД, breaking change, скриншоты UI).
- `.github/ISSUE_TEMPLATE/bug_report.md` — bug с воспроизведением и логами.
- `.github/ISSUE_TEMPLATE/feature_request.md` — фича с user story и acceptance criteria.
- `.github/ISSUE_TEMPLATE/config.yml` — отключает «Open a blank issue».

---

## 6.2. Docker

### 6.2.1. Принципы

| Принцип | Реализация |
| --- | --- |
| **Multi-stage** | `base → dev` (с reload и dev-deps), `base → prod` (минимум). Dev-стадия в `apps/api/Dockerfile`, prod — отдельная FROM с копированием `site-packages` |
| **Минимальный финальный образ** | `python:3.12-slim` (~80 МБ) для api; `nginx:1.27-alpine` (~20 МБ) для web. Distroless рассматривался, но `pycrdt` требует glibc и выводит сложности |
| **Non-root** | `useradd app` в prod, `USER app`, `chown` на копируемые файлы |
| **HEALTHCHECK** | `curl /healthz` для api, `wget /` для web |
| **Кэширование зависимостей** | `pyproject.toml` копируется отдельно от `app/` — apt-кэш + uv-кэш используется до изменения зависимостей |
| **Без секретов** | `.env.example` коммитим, `.env` — нет. В prod секреты приезжают из Yandex Cloud Lockbox / env vars Compute Cloud |
| **`.dockerignore`** | исключает `.venv`, `node_modules`, `.git`, `tests/`, `docs/`, `__pycache__` — это ускоряет билд и не светит метаданные |
| **Reproducible** | пиннинг версий: `uv 0.4.18`, `pnpm 9.6`. Локов файлы `uv.lock` и `pnpm-lock.yaml` коммитятся (генерируются при первом `make up`) |

### 6.2.2. apps/api/Dockerfile (резюме)

Файл уже существует (см. реализацию в разделе 4). Stages:

1. **`base`** — Python 3.12-slim + apt build deps + uv + установка `pyproject.toml` (production deps).
2. **`dev`** — добавляет `.[dev]`, копирует код, `uvicorn --reload`.
3. **`prod`** — отдельный slim-образ, копирует `site-packages` из `base`, добавляет non-root `app`, `gunicorn` с `UvicornWorker × 2`, `HEALTHCHECK` на `/healthz`.

Размер финального prod-образа: ~ 200 МБ (зависит от транзитивных бинарей `pycrdt`/`asyncpg`).

### 6.2.3. apps/web/Dockerfile

Тоже multi-stage:

1. **`build`** (`node:20-alpine`) — `pnpm install --frozen-lockfile && pnpm build` → артефакт в `/app/dist`.
2. **`runtime`** (`nginx:1.27-alpine`) — копирует `dist` в `/usr/share/nginx/html`, кладёт `nginx.conf` с SPA-fallback и кэш-заголовками.

Размер финального образа: ~ 25 МБ. Раздаётся с CDN-хедерами (`Cache-Control: public, max-age=31536000, immutable` для `/assets/*`, `no-cache` для `index.html`).

В Yandex Cloud вариант с nginx-образом не нужен в проде (статика идёт в Object Storage + CDN), но он полезен для on-prem / docker-compose / preview-окружений.

### 6.2.4. infra/docker-compose.yml

Уже существует. Поднимает: `postgres`, `redis`, `mailhog`, `api` (dev-target), `web` (на ноде). Healthcheck'и + `depends_on: condition: service_healthy`. Volumes для `pgdata` и `node_modules`.

---

## 6.3. README

`README.md` в корне репозитория содержит:

1. **TL;DR** — что это, скриншот канваса с двумя курсорами, badges (CI, license, docker pulls).
2. **Архитектурный обзор** — короткое описание модульного монолита + ссылки на UML-диаграммы (`docs/02_architecture_uml.md`).
3. **Технологический стек** — таблица из раздела 3.
4. **Структура проекта** — дерево с пояснениями.
5. **Быстрый старт** — `cp .env.example .env && make up && make migrate && make seed && open http://localhost:5173`.
6. **Переменные окружения** — таблица с дефолтами, ссылка на `.env.example`.
7. **Команды миграций и сидов** — `make migrate`, `make migrate-create m="..."`, `make downgrade`, `make seed`.
8. **Тесты** — `make test`, `make test-fuzz`, `make e2e`.
9. **Деплой в Yandex Cloud** — короткий блок со ссылкой на полный `docs/07_deployment.md`.
10. **Roadmap, ограничения, лицензия** — в конце.

Скриншоты и гифки UI — в `docs/screenshots/` (на учебном проекте — заглушки, реальные снимаются после первого `make up`).

---

## 6.4. Резюме раздела

- **Стратегия ветвления**: Trunk-based с feature-ветками и squash-merge; Conventional Commits через commitlint pre-commit.
- **Защита `main`**: required reviews + required CI checks (`api-lint`, `api-tests`, `fuzz`, `web-lint-test`).
- **Шаблоны** PR / Bug / Feature / CODEOWNERS / Dependabot — в `.github/`.
- **Dockerfile**: API — multi-stage с dev и prod, non-root, healthcheck, кэш слоёв через раздельный `pyproject.toml`. Web — отдельный nginx-образ для on-prem/preview, в проде Yandex Cloud статика в Object Storage + CDN.
- **README** — единая точка входа: быстрый старт, env, миграции, тесты, деплой, roadmap.
- Все артефакты раздела созданы и лежат в репозитории.
