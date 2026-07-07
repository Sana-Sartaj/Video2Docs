# Development image for the Next.js web app (see ARCHITECTURE.md Section 1).
FROM node:20-slim

RUN corepack enable

WORKDIR /app
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml* ./
COPY apps/web ./apps/web
COPY packages/ts ./packages/ts

RUN pnpm install --frozen-lockfile || pnpm install

WORKDIR /app/apps/web
EXPOSE 3000

CMD ["pnpm", "dev"]
