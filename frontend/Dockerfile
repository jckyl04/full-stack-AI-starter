# Build context: project root (set in docker-compose.yml)

# ── Stage 1: generate TypeScript types from shared Pydantic schemas ───
FROM python:3.12-slim AS type-gen

WORKDIR /codegen

COPY shared/ ./shared/
COPY scripts/generate_types.py ./scripts/generate_types.py

RUN pip install --no-cache-dir pydantic pydantic-settings && \
    mkdir -p frontend/src/types && \
    python scripts/generate_types.py && \
    test -f frontend/src/types/api.ts


# ── Stage 2: install Node dependencies ───
FROM node:22-alpine AS deps

WORKDIR /app

COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --prefer-offline 2>/dev/null || npm install


# ── Stage 3: build Next.js ───
FROM node:22-alpine AS builder

WORKDIR /app

COPY --from=deps /app/node_modules ./node_modules
COPY frontend/ .

# Overwrite with freshly generated types from Stage 1
COPY --from=type-gen /codegen/frontend/src/types/api.ts ./src/types/api.ts

ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build


# ── Stage 4: minimal production image ───
FROM node:22-alpine AS runner

WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

RUN addgroup --system --gid 1001 nodejs && \
    adduser --system --uid 1001 nextjs

COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs

EXPOSE 3000

CMD ["node", "server.js"]
