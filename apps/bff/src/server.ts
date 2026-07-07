import Fastify from 'fastify';

import type { Env } from './config.js';
import { createLogger } from './logger.js';

/**
 * Builds the Fastify instance. Only a health check is registered — request
 * routing/auth/rate-limiting middleware and proxied routes to core-api are
 * added as each backend module lands (see IMPLEMENTATION_ROADMAP.md Tier 7).
 */
export function buildServer(env: Env) {
  const logger = createLogger(env);
  const app = Fastify({ loggerInstance: logger });

  app.get('/healthz', async () => ({ status: 'ok' }));

  return app;
}
