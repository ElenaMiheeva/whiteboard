# Contributing

Спасибо, что заглянули! Этот документ описывает, как работать с репозиторием.
Полная стратегия — в [docs/06_versioning_docker_readme.md](docs/06_versioning_docker_readme.md).

---

## 1. Подготовка окружения

```bash
git clone <repo-url>
cd whiteboard
cp .env.example .env

# Установить pre-commit (один раз)
pip install pre-commit
pre-commit install
pre-commit install --hook-type commit-msg

# Поднять стек
make up
make migrate
make seed
```

---

## 2. Стратегия ветвления

`main` — защищённая, в неё попадаем только через PR со squash-merge и зелёным CI.

Ветки:

| Префикс | Когда |
| --- | --- |
| `feat/<slug>` | новая функциональность |
| `fix/<slug>` | исправление бага |
| `refactor/<slug>` | реорганизация без изменения поведения |
| `docs/<slug>` | только документация |
| `chore/<slug>` | служебное (CI, deps) |
| `test/<slug>` | только тесты |
| `hotfix/<slug>` | срочный прод-фикс от тега релиза |

Ветки короткоживущие — старайтесь сливать в течение 1–2 дней.

---

## 3. Conventional Commits

Все commit message проходят `commitlint` (хук `commit-msg`). Формат:

```
<type>(<scope>): <subject>

<body, опционально>

<footer, опционально — BREAKING CHANGE / Refs #123>
```

Допустимые `type`: `feat`, `fix`, `chore`, `refactor`, `docs`, `test`, `perf`, `style`, `build`, `ci`, `revert`.

Хорошие примеры:

```
feat(auth): add refresh-token rotation
fix(realtime): reject oversized binary frames with 1009
docs(readme): add Yandex Cloud deploy steps
chore(deps): bump pycrdt to 0.9.13
test(ws): add race-condition fuzz scenario for 4 editors
```

`subject` — императив, без точки в конце, ≤ 72 символов.

---

## 4. Локальные проверки перед PR

```bash
make lint         # ruff + mypy + eslint
make test-api     # backend unit + integration
make test-web     # vitest + playwright
make test-fuzz    # schemathesis + ws-fuzzer (можно реже)
```

Pre-commit ловит большинство нарушений автоматически. Если хук падает — починить и переставить (`git add -p && git commit`), а **не** обходить через `--no-verify`.

---

## 5. PR-чек-лист

- [ ] Описание PR содержит мотивацию (зачем) и краткий обзор изменений (что).
- [ ] Если меняется БД — добавлена Alembic-миграция и проверен `downgrade`.
- [ ] Если меняется WS-протокол — обновлены и Pydantic-схемы (`apps/api/app/realtime/schemas.py`), и Zod-схемы (`packages/shared/src/ws-events.ts`).
- [ ] Добавлены unit/integration тесты на новое поведение.
- [ ] Если меняется UI — приложен скриншот / гифка.
- [ ] CI зелёный (`api-lint`, `api-tests`, `fuzz`, `web-lint-test`).

---

## 6. Релиз

1. Убедиться, что `main` зелёный и содержит все нужные изменения.
2. Поставить тег по SemVer:
   ```bash
   git tag v0.2.0
   git push --tags
   ```
3. CI workflow `deploy-api.yml` соберёт образ, запушит в Yandex Container Registry,
   перекатит Instance Group и опубликует release notes из commit-сообщений (через `release-please` или вручную).

---

## 7. Где задавать вопросы

- Баг — `New Issue` → `Bug report`.
- Идея фичи — `New Issue` → `Feature request`.
- Вопрос по архитектуре или скоупу — Discussions / комментарий в PR.
