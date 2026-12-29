FROM node:22-bookworm-slim AS construir
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:22-bookworm-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=construir /app/.next/standalone ./
COPY --from=construir /app/.next/static ./.next/static
USER node
CMD ["node", "server.js"]
