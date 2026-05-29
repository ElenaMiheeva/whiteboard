# Раздел 7. Развёртывание в облаке (Yandex Cloud)

> Артефакт: целевая топология, IaC через terraform, CI/CD на GitHub Actions, домены/TLS,
> observability и чек-лист продакшен-готовности.

---

## 7.1. Выбор платформы — Yandex Cloud

Решение зафиксировано в разделе 2.2.4. Кратко:

- **Yandex Cloud** ✅ — единый managed-стек (Compute, Managed PostgreSQL, Managed Redis, Object Storage, CDN, ALB, Container Registry, Certificate Manager, Cloud DNS), активный грант на старт, российский IaaS — снимает вопросы с оплатой и юрисдикцией данных для академического проекта; нативный WebSocket в ALB.
- **Selectel** — дешевле VPS, но меньше managed-сервисов и хуже автоматизация — отвергнут.
- **VK Cloud** — сопоставим по сервисам, но менее зрелое API — отвергнут.
- **AWS / GCP** — вне фокуса.

Альтернативный путь (Kubernetes Managed Service for Kubernetes) рассмотрен и отвергнут как
overkill для одного приложения с двумя VM. При росте — план миграции описан в §7.7.

---

## 7.2. Целевая топология

См. Deployment-диаграмму в разделе 2.2.4. Резюме компонентов:

| Компонент | Сервис Yandex Cloud | Размер (стартовый) | Назначение |
| --- | --- | --- | --- |
| API + WS | **Compute Cloud — Instance Group** | 2 × `b3-c2-m4` (2 vCPU, 4 GB) в `ru-central1-a` и `-b` | Запускает Docker-образ из Container Registry; стартап-скрипт тянет `cr.yandex/<reg>/api:<tag>` и `docker run` |
| Load balancer | **Application Load Balancer (L7)** | 1 balancer + 1 listener (HTTPS) | TLS-терминация, WebSocket-upgrade, health-check `/healthz`, sticky cookie по `boardId` |
| БД | **Managed Service for PostgreSQL 16** | `s3.micro` (2 vCPU, 4 GB), 20 GB SSD, HA из master + replica | Основное хранилище |
| Кэш / pub-sub | **Managed Service for Redis 7.4** | `hm3-c2-m4`, 1 shard + 1 replica | pub/sub, rate-limit, denylist |
| Статика SPA | **Object Storage** + **Cloud CDN** | bucket `web-spa-prod` (static website hosting) | Раздача собранного фронта |
| Образы | **Container Registry** | приватный реестр `cr.yandex/<reg-id>` | Хранилище Docker-образов api |
| TLS | **Certificate Manager** | managed Let's Encrypt | Привязка к ALB |
| DNS | **Cloud DNS** | публичная зона `example.ru` | `app.example.ru` → CDN, `api.example.ru` → ALB |
| Секреты | **Lockbox** | 1 secret «whiteboard-api» | `JWT_SECRET`, `SENTRY_DSN`, `FRONTEND_URL` |
| Error tracking | **Sentry.io** (внешний) | Free tier | error stacktraces |

**Бюджетный fallback**, если грант не тянет: одна VM `b3-c2-m4` с docker-compose,
в котором запускается api + postgres + redis локально. Деградирует HA и масштабирование,
но удовлетворяет учебным NFR на одну доску с ≤ 5 пользователями.

---

## 7.3. Инфраструктура как код — Terraform

Файлы в `infra/yc/`. Минимальный набор:

```
infra/yc/
├── main.tf
├── variables.tf
├── network.tf
├── compute.tf
├── managed_db.tf
├── object_storage.tf
├── alb.tf
├── dns.tf
├── terraform.tfvars.example
└── README.md
```

### 7.3.1. `main.tf` — провайдер и backend

```hcl
terraform {
  required_version = ">= 1.6"
  required_providers {
    yandex = {
      source  = "yandex-cloud/yandex"
      version = "~> 0.110"
    }
  }
  backend "s3" {
    endpoint   = "storage.yandexcloud.net"
    bucket     = "whiteboard-tfstate"
    region     = "ru-central1"
    key        = "prod/terraform.tfstate"
    skip_region_validation      = true
    skip_credentials_validation = true
  }
}

provider "yandex" {
  cloud_id  = var.yc_cloud_id
  folder_id = var.yc_folder_id
  zone      = "ru-central1-a"
}
```

### 7.3.2. `network.tf` — VPC, подсети, security group

```hcl
resource "yandex_vpc_network" "wb" { name = "wb-net" }

resource "yandex_vpc_subnet" "a" {
  name           = "wb-subnet-a"
  zone           = "ru-central1-a"
  network_id     = yandex_vpc_network.wb.id
  v4_cidr_blocks = ["10.10.1.0/24"]
}
resource "yandex_vpc_subnet" "b" {
  name           = "wb-subnet-b"
  zone           = "ru-central1-b"
  network_id     = yandex_vpc_network.wb.id
  v4_cidr_blocks = ["10.10.2.0/24"]
}

resource "yandex_vpc_security_group" "api_sg" {
  name        = "wb-api-sg"
  network_id  = yandex_vpc_network.wb.id
  ingress {
    protocol       = "TCP"
    description    = "ALB → api 8000"
    v4_cidr_blocks = ["198.18.235.0/24", "198.18.248.0/24"] # Yandex ALB health-check ranges
    port           = 8000
  }
  egress {
    protocol       = "ANY"
    v4_cidr_blocks = ["0.0.0.0/0"]
  }
}
```

### 7.3.3. `compute.tf` — Instance Group

```hcl
data "yandex_compute_image" "container_optimized" {
  family = "container-optimized-image"
}

resource "yandex_compute_instance_group" "api" {
  name                = "wb-api"
  service_account_id  = yandex_iam_service_account.api.id
  instance_template {
    platform_id = "standard-v3"
    resources { cores = 2; memory = 4 }
    boot_disk { initialize_params { image_id = data.yandex_compute_image.container_optimized.id; size = 20 } }
    network_interface {
      network_id         = yandex_vpc_network.wb.id
      subnet_ids         = [yandex_vpc_subnet.a.id, yandex_vpc_subnet.b.id]
      nat                = true
      security_group_ids = [yandex_vpc_security_group.api_sg.id]
    }
    metadata = {
      docker-container-declaration = file("${path.module}/api-container.yaml")
      user-data                    = file("${path.module}/cloud-init.yaml")
    }
    service_account_id = yandex_iam_service_account.api.id
  }
  scale_policy {
    fixed_scale { size = 2 }
  }
  allocation_policy {
    zones = ["ru-central1-a", "ru-central1-b"]
  }
  deploy_policy {
    max_unavailable = 1
    max_creating    = 1
    max_expansion   = 1
    max_deleting    = 1
  }
}
```

`api-container.yaml` — описывает запуск `cr.yandex/<reg>/api:${var.api_tag}` с env-переменными из Lockbox.

### 7.3.4. `managed_db.tf` — Postgres + Redis

```hcl
resource "yandex_mdb_postgresql_cluster" "main" {
  name        = "wb-pg"
  environment = "PRODUCTION"
  network_id  = yandex_vpc_network.wb.id
  config {
    version = "16"
    resources {
      resource_preset_id = "s3.micro"
      disk_type_id       = "network-ssd"
      disk_size          = 20
    }
  }
  host { zone = "ru-central1-a"; subnet_id = yandex_vpc_subnet.a.id; assign_public_ip = false }
  host { zone = "ru-central1-b"; subnet_id = yandex_vpc_subnet.b.id; assign_public_ip = false; replication_source_name = "wb-pg-a" }
  maintenance_window { type = "WEEKLY"; day = "MON"; hour = 4 }
}

resource "yandex_mdb_postgresql_database" "app" {
  cluster_id = yandex_mdb_postgresql_cluster.main.id
  name       = "whiteboard"
  owner      = "whiteboard"
}
resource "yandex_mdb_postgresql_user" "app" {
  cluster_id = yandex_mdb_postgresql_cluster.main.id
  name       = "whiteboard"
  password   = var.pg_password
}

resource "yandex_mdb_redis_cluster" "cache" {
  name        = "wb-redis"
  environment = "PRODUCTION"
  network_id  = yandex_vpc_network.wb.id
  config {
    version  = "7.2"
    password = var.redis_password
  }
  resources {
    resource_preset_id = "hm3-c2-m4"
    disk_size          = 16
  }
  host { zone = "ru-central1-a"; subnet_id = yandex_vpc_subnet.a.id }
  host { zone = "ru-central1-b"; subnet_id = yandex_vpc_subnet.b.id }
}
```

### 7.3.5. `alb.tf` — Application Load Balancer

```hcl
resource "yandex_alb_target_group" "api" {
  name = "wb-api-targets"
  dynamic "target" {
    for_each = yandex_compute_instance_group.api.instances
    content {
      subnet_id  = target.value.network_interface.0.subnet_id
      ip_address = target.value.network_interface.0.ip_address
    }
  }
}

resource "yandex_alb_backend_group" "api" {
  name = "wb-api-backends"
  http_backend {
    name             = "api"
    weight           = 1
    port             = 8000
    target_group_ids = [yandex_alb_target_group.api.id]
    healthcheck {
      timeout  = "3s"
      interval = "10s"
      http_healthcheck { path = "/healthz" }
    }
    # включение sticky session по cookie
    load_balancing_config {
      mode = "ROUND_ROBIN"
    }
    session_affinity {
      cookie { name = "wb_board"; ttl = "3600s" }
    }
  }
}

resource "yandex_alb_http_router" "api" { name = "wb-api-router" }
resource "yandex_alb_virtual_host" "api" {
  name           = "wb-api-vhost"
  http_router_id = yandex_alb_http_router.api.id
  authority      = ["api.example.ru"]
  route {
    name = "all"
    http_route { http_route_action { backend_group_id = yandex_alb_backend_group.api.id; timeout = "60s" } }
  }
}

resource "yandex_alb_load_balancer" "main" {
  name       = "wb-alb"
  network_id = yandex_vpc_network.wb.id
  allocation_policy {
    location { zone_id = "ru-central1-a"; subnet_id = yandex_vpc_subnet.a.id }
    location { zone_id = "ru-central1-b"; subnet_id = yandex_vpc_subnet.b.id }
  }
  listener {
    name = "https"
    endpoint {
      address  { external_ipv4_address {} }
      ports    = [443]
    }
    tls {
      default_handler {
        http_handler { http_router_id = yandex_alb_http_router.api.id }
        certificate_ids = [yandex_cm_certificate.api.id]
      }
    }
  }
}
```

### 7.3.6. `object_storage.tf` — статика SPA + CDN

```hcl
resource "yandex_storage_bucket" "web" {
  bucket = "whiteboard-web-prod"
  acl    = "public-read"
  website {
    index_document = "index.html"
    error_document = "index.html"   # SPA fallback
  }
}

resource "yandex_cdn_resource" "web" {
  cname    = "app.example.ru"
  origin_group_id = yandex_cdn_origin_group.web.id
  ssl_certificate { type = "lets_encrypt_gcore" }
  options {
    static_response_headers = {
      "Cache-Control" = "public, max-age=31536000, immutable"
    }
  }
}
```

### 7.3.7. Применение

```bash
cd infra/yc
cp terraform.tfvars.example terraform.tfvars
# заполнить yc_cloud_id, yc_folder_id, pg_password, redis_password, jwt_secret

yc iam create-token > /dev/null   # авторизация
terraform init
terraform plan -out tfplan
terraform apply tfplan
```

Первый `apply` создаёт сеть, кластеры БД и Redis (~10–15 мин), VM, ALB,
Certificate Manager, DNS. Дальше деплой нового кода — это `terraform apply -target=yandex_compute_instance_group.api -var=api_tag=<sha>`, что заменяет VMs в группе по `deploy_policy` (zero downtime).

---

## 7.4. CI/CD на GitHub Actions

Файл `.github/workflows/deploy-api.yml`:

```yaml
name: deploy-api

on:
  push:
    branches: [main]
  workflow_dispatch:

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    outputs:
      tag: ${{ steps.meta.outputs.tag }}
    steps:
      - uses: actions/checkout@v4
      - id: meta
        run: echo "tag=$(git rev-parse --short HEAD)" >> "$GITHUB_OUTPUT"
      - uses: docker/setup-buildx-action@v3
      - uses: yc-actions/yc-cr-login@v3
        with:
          yc-sa-json-credentials: ${{ secrets.YC_SA_JSON_CREDENTIALS }}
      - uses: docker/build-push-action@v6
        with:
          context: ./apps/api
          target: prod
          push: true
          tags: |
            cr.yandex/${{ secrets.YC_REGISTRY_ID }}/api:${{ steps.meta.outputs.tag }}
            cr.yandex/${{ secrets.YC_REGISTRY_ID }}/api:latest
          cache-from: type=gha
          cache-to: type=gha,mode=max

  migrate:
    needs: build-and-push
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: yc-actions/yc-cli@v1
        with:
          yc-sa-json-credentials: ${{ secrets.YC_SA_JSON_CREDENTIALS }}
      # запускаем разовый job с alembic upgrade head через managed Postgres connection
      - run: |
          docker run --rm \
            -e DATABASE_URL="${{ secrets.DATABASE_URL }}" \
            cr.yandex/${{ secrets.YC_REGISTRY_ID }}/api:${{ needs.build-and-push.outputs.tag }} \
            alembic upgrade head

  deploy:
    needs: [build-and-push, migrate]
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
      - run: |
          cd infra/yc
          terraform init -input=false
          terraform apply -input=false -auto-approve \
            -var="api_tag=${{ needs.build-and-push.outputs.tag }}" \
            -target=yandex_compute_instance_group.api
        env:
          YC_TOKEN: ${{ secrets.YC_TOKEN }}
```

Файл `.github/workflows/deploy-web.yml`:

```yaml
name: deploy-web
on:
  push:
    branches: [main]
    paths:
      - 'apps/web/**'
      - 'packages/shared/**'

jobs:
  build-and-upload:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
        with: { version: 9 }
      - uses: actions/setup-node@v4
        with: { node-version: 20, cache: pnpm }
      - run: pnpm install --frozen-lockfile
      - run: pnpm --filter @whiteboard/web build
        env:
          VITE_API_URL: https://api.example.ru
          VITE_WS_URL: wss://api.example.ru
      - uses: yc-actions/yc-storage-upload@v1
        with:
          yc-sa-json-credentials: ${{ secrets.YC_SA_JSON_CREDENTIALS }}
          bucket: whiteboard-web-prod
          src: apps/web/dist
          dst: /
      - name: invalidate CDN
        run: |
          yc cdn cache purge --resource-id ${{ secrets.YC_CDN_RESOURCE_ID }} --path '/*'
```

Секреты GitHub Actions (в Settings → Secrets):

| Имя | Что |
| --- | --- |
| `YC_SA_JSON_CREDENTIALS` | service-account JSON-ключ (роли `editor`, `container-registry.images.pusher`, `mdb.user`) |
| `YC_TOKEN` | OAuth-токен для terraform (или генерируется из SA JSON в job'е) |
| `YC_REGISTRY_ID` | id Container Registry |
| `YC_CDN_RESOURCE_ID` | id CDN-ресурса для purge |
| `DATABASE_URL` | DSN managed PG для миграций (с public_ip=false работает через CI internal-route к managed PG — используем bastion или временно поднятый прокси; в простом варианте — managed PG с публичным IP и whitelist GitHub IP) |

---

## 7.5. Домены и TLS

1. Зарегистрировать домен `example.ru` (любой регистратор).
2. В Cloud DNS создать зону `example.ru.`, делегировать NS-записи у регистратора.
3. Записи:
   - `app.example.ru` → CNAME на CDN-endpoint.
   - `api.example.ru` → A на адрес ALB (через `yandex_alb_load_balancer.main.listener[0].endpoint.0.address.0.external_ipv4_address.0.address`).
4. Certificate Manager:
   - `app.example.ru` — managed Let's Encrypt, валидация через CDN.
   - `api.example.ru` — managed Let's Encrypt, валидация через DNS (Cloud DNS).
5. HSTS включаем на ALB вручную через response headers; CORS — на стороне FastAPI через `ALLOWED_ORIGINS=https://app.example.ru`.

---

## 7.6. Observability

| Слой | Инструмент | Что |
| --- | --- | --- |
| **Метрики** | Yandex Monitoring | CPU/Memory VM, RPS / latency / 5xx ALB, connections / commits Managed PG, ops/sec Redis |
| **Логи** | Yandex Cloud Logging | stdout api-контейнеров; запросы ALB |
| **Error tracking** | Sentry (внешний) | стектрейсы — у FastAPI через `sentry-sdk[fastapi]`, у фронта через `@sentry/react` |
| **Алерты** | Yandex Monitoring → notification channel: Telegram бот | 5xx > 5% за 5 мин, latency p95 > 500 мс, replica lag > 30 с, disk usage > 80% |
| **Дашборд** | Yandex Monitoring dashboard | overall request rate, p50/p95/p99, ошибки по коду, активные WS-соединения, snapshot rate |

---

## 7.7. Чек-лист продакшен-готовности

### Безопасность
- [ ] `JWT_SECRET` ≥ 32 случайных байта, в Lockbox; **разный** для prod/staging.
- [ ] `pg_password`, `redis_password` сгенерированы `openssl rand -base64 24`, в Lockbox.
- [ ] Managed PG/Redis без публичного IP — VM ходят через приватную сеть.
- [ ] SG для api разрешает входящий трафик только из health-check-диапазонов ALB.
- [ ] Argon2id-параметры зафиксированы (см. `security.py`).
- [ ] CORS — whitelist строго `https://app.example.ru`, без `*`.
- [ ] HSTS включён, минимум TLS 1.2.
- [ ] Rate limit активен (login: 10/min/IP, WS: 200 msg/sec/conn).
- [ ] Audit log пишется (см. `audit_logs`).

### Надёжность и восстановление
- [ ] PG: автоматические бэкапы 7 дней + WAL streaming на реплику в другой зоне.
- [ ] Тренировка восстановления: восстановить PG из snapshot на тестовый кластер — раз в квартал.
- [ ] RPO ≤ 5 мин: WAL + снапшоты Y.Doc каждые 30 с.
- [ ] RTO ≤ 30 мин: managed-restore + `terraform apply`.
- [ ] Instance Group: `max_unavailable=1` → zero-downtime rolling restart.
- [ ] Healthcheck `/healthz` отдаёт 200 только если БД и Redis доступны (надо доработать — сейчас всегда 200).

### Производительность
- [ ] CDN кэширует `/assets/*` на 1 год (immutable, по hash в имени файла).
- [ ] `index.html` — `Cache-Control: no-cache`.
- [ ] Bundle тяжёлых JS-чанков разделён (`vite.config.ts: manualChunks` — react/yjs/konva).
- [ ] gzip/brotli включены на nginx + CDN.

### Operational
- [ ] CI workflows зелёные на main.
- [ ] Conventional Commits + защищённая main + required reviewers.
- [ ] Dependabot обновляет deps еженедельно (`.github/dependabot.yml`).
- [ ] Sentry получает события (smoke-test через `/healthz?force-error=1` после деплоя).
- [ ] Runbook на основные инциденты: «PG лагает», «Redis недоступен», «api OOM».

### Защита от DDoS / базового абуза
- [ ] Yandex Smart Web Security (DDoS protection) на ALB включён.
- [ ] Rate limit per-user (через JWT sub в Redis) + per-IP.
- [ ] Капча на `/register` (опционально, при росте абуза).

### Политика данных
- [ ] Документ retention: `audit_logs` — 90 дней (cron task / partition drop).
- [ ] Soft-deleted доски жёстко удаляются через 30 дней.
- [ ] Согласие на cookie / privacy notice (если будут пользователи из ЕС).

---

## 7.8. Путь к Kubernetes — на будущее

Если приложение перерастёт две VM и подобный setup, миграция в **Managed Service for Kubernetes (MK8s)** идёт без переписывания приложения:

1. Helm chart `whiteboard-api/` с deployment (replicas=2), service ClusterIP, HPA по CPU.
2. Ingress через ALB Ingress Controller — те же ALB, что в текущей конфигурации, но управляются через `Ingress` ресурс.
3. ConfigMap из `.env`, Secret из Lockbox через [yc-secret-controller](https://yandex.cloud/ru/docs/managed-kubernetes/tutorials/secret-management).
4. PostgreSQL и Redis остаются managed-сервисами — мы не запускаем БД в кластере.

В roadmap, но не для MVP — сложность управления возрастает кратно, выгода для одного приложения с двумя VM мала.

---

## 7.9. Итоговые публичные URL (placeholder)

После применения terraform и DNS-делегирования:

| Сервис | URL |
| --- | --- |
| Фронтенд | <https://app.example.ru> |
| API | <https://api.example.ru> |
| OpenAPI docs | <https://api.example.ru/docs> |
| Healthcheck | <https://api.example.ru/healthz> |
| Status page | (если нужна) — отдельно через UptimeRobot или Better Stack, не в этом скоупе |

---

## 7.10. Резюме раздела

- **Платформа**: Yandex Cloud, обоснован в §7.1.
- **Топология**: 2× Compute Cloud за Application Load Balancer + Managed PostgreSQL (master+replica) + Managed Redis + Object Storage с Cloud CDN + Container Registry + Certificate Manager + Cloud DNS + Lockbox.
- **IaC**: terraform-снипеты для всех слоёв (см. §7.3).
- **CI/CD**: `deploy-api.yml` (build → push → migrate → apply infra) и `deploy-web.yml` (build → upload → CDN purge), оба триггерятся пушем в `main`.
- **Бюджетный fallback** для гранта: одна VM с docker-compose.
- **Чек-лист** продакшен-готовности в §7.7 — пройти перед открытием публичной регистрации.
- **k8s** как roadmap, не для MVP.
