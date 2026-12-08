# Builds the React UI and serves it with nginx, which also proxies /api and /ws to the Django container,
# so the browser only ever talks to ONE origin (no CORS problems, works from any PC on the LAN).
FROM node:22 AS build
WORKDIR /app
COPY package.json ./
# --ignore-scripts: skips the Electron download and the native better-sqlite3 build; neither is needed for a web build
RUN npm install --ignore-scripts --no-audit --no-fund
COPY . .
RUN npx vite build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
