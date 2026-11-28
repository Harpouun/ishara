# Front end image: the Next.js static export served by nginx on Azure Container Apps.
# Azure Static Web Apps is not offered in the subscription's allowed regions (ADR-013).
# Build from the repo root:
#   docker build -f infra/web/Dockerfile --build-arg NEXT_PUBLIC_API_URL=https://... .
FROM node:22-alpine AS build
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./

# NEXT_PUBLIC_* values are compiled into the bundle and readable by anyone: never a secret.
ARG NEXT_PUBLIC_API_URL
ARG NEXT_PUBLIC_CLIPS_BASE_URL=""
ARG NEXT_PUBLIC_APP_ENV=dev
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL \
    NEXT_PUBLIC_CLIPS_BASE_URL=$NEXT_PUBLIC_CLIPS_BASE_URL \
    NEXT_PUBLIC_APP_ENV=$NEXT_PUBLIC_APP_ENV \
    NEXT_PUBLIC_MOCK=0 \
    NEXT_TELEMETRY_DISABLED=1
RUN test -n "$NEXT_PUBLIC_API_URL" && npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine
COPY infra/web/nginx.conf /etc/nginx/conf.d/default.conf
COPY infra/web/security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY --from=build /src/frontend/out /usr/share/nginx/html
EXPOSE 8080
