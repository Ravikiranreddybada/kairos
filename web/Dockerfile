# Web UI: build the Vite app, serve it with nginx, and proxy /v1 to the API.
# FastAPI checks the caller credential forwarded by nginx.
FROM node:22-slim AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
# The image runs envsubst on /etc/nginx/templates/*.template at start.
# Only KAIROS_* variables are substituted, so nginx's own $host etc. are left alone.
ENV KAIROS_API_URL=http://api:8000 \
    NGINX_ENVSUBST_FILTER=^KAIROS_
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /web/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s CMD wget -qO- http://127.0.0.1/ >/dev/null || exit 1
