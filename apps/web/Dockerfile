FROM node:24-bookworm-slim AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1 API_ORIGIN=http://api:9000 RADIO_ORIGIN=http://radio:9010
COPY package*.json ./
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export npm_config_cafile=/run/secrets/ca; fi && npm ci --fetch-retries=1 --no-fund --no-audit
COPY . .
RUN npm run build
FROM node:24-bookworm-slim
WORKDIR /app
ENV NODE_ENV=production HOSTNAME=0.0.0.0 NEXT_TELEMETRY_DISABLED=1
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
USER node
CMD ["node","server.js"]
