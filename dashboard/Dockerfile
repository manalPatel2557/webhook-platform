# Next.js dashboard and portal pages (V1.1). Multi-stage: only the standalone server ships.
FROM node:22-slim AS build
WORKDIR /app
COPY package.json ./
# shortcut: no lockfile yet; run `npm install` once and commit package-lock.json, then `npm ci`
RUN npm install --no-audit --no-fund
COPY . .
RUN npm run build

FROM node:22-slim
ENV NODE_ENV=production PORT=3000 HOSTNAME=0.0.0.0 NEXT_TELEMETRY_DISABLED=1
WORKDIR /app
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
USER 10001:10001
EXPOSE 3000
CMD ["node", "server.js"]
