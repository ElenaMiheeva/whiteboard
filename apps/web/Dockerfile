# syntax=docker/dockerfile:1.7

# ============== build SPA ==============
FROM node:20-alpine AS build

ENV PNPM_HOME=/pnpm
ENV PATH="$PNPM_HOME:$PATH"
RUN corepack enable && corepack prepare pnpm@9.6.0 --activate

WORKDIR /repo

# Контекст сборки — корень монорепо. Сначала только манифесты для кэша pnpm install.
COPY pnpm-workspace.yaml package.json ./
COPY packages/shared/package.json ./packages/shared/
COPY apps/web/package.json ./apps/web/

RUN pnpm install --frozen-lockfile --filter @whiteboard/web... || pnpm install --filter @whiteboard/web...

# теперь исходники
COPY packages/shared ./packages/shared
COPY apps/web ./apps/web

WORKDIR /repo/apps/web

ARG VITE_API_URL=https://api.example.ru
ARG VITE_WS_URL=wss://api.example.ru
ENV VITE_API_URL=$VITE_API_URL
ENV VITE_WS_URL=$VITE_WS_URL

RUN pnpm build

# ============== runtime: nginx static ==============
FROM nginx:1.31.2-alpine AS runtime

# non-root user уже есть в образе (nginx group), но переключение требует
# правок прав на /var/cache/nginx и /var/run — оставляем дефолтный для простоты,
# в проде Yandex Cloud статика всё равно идёт через Object Storage + CDN.

COPY apps/web/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /repo/apps/web/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -qO- http://localhost/ >/dev/null 2>&1 || exit 1

CMD ["nginx", "-g", "daemon off;"]
