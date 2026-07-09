import { z } from 'zod';

/**
 * Typed, validated environment configuration for the BFF. Fails fast at
 * startup on a missing/malformed value instead of surfacing as a runtime
 * error deep in a request handler.
 */
const envSchema = z.object({
  NODE_ENV: z.enum(['development', 'test', 'production']).default('development'),
  PORT: z.coerce.number().default(4000),
  LOG_LEVEL: z.enum(['fatal', 'error', 'warn', 'info', 'debug', 'trace']).default('info'),
  CORE_API_URL: z.string().url().default('http://localhost:8000'),
  CLERK_SECRET_KEY: z.string().optional(),
  CLERK_JWKS_URL: z.string().url().optional(),
  CLERK_ISSUER: z.string().url().optional(),
  INTERNAL_API_TOKEN: z.string().optional(),
});

export type Env = z.infer<typeof envSchema>;

export function loadConfig(source: NodeJS.ProcessEnv = process.env): Env {
  const parsed = envSchema.safeParse(source);
  if (!parsed.success) {
    throw new Error(`Invalid environment configuration: ${parsed.error.message}`);
  }
  return parsed.data;
}
