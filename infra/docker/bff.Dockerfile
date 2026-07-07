# Development image for the BFF / API gateway (see ARCHITECTURE.md Section 11).
FROM node:20-slim

RUN corepack enable

WORKDIR /app
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml* ./
COPY apps/bff ./apps/bff
COPY packages/ts ./packages/ts

RUN pnpm install --frozen-lockfile || pnpm install

WORKDIR /app/apps/bff
EXPOSE 4000

CMD ["pnpm", "dev"]
