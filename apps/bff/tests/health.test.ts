import { describe, expect, it } from 'vitest';

import { loadConfig } from '../src/config.js';
import { buildServer } from '../src/server.js';

describe('GET /healthz', () => {
  it('returns ok', async () => {
    const app = buildServer(loadConfig({ NODE_ENV: 'test' }));
    const response = await app.inject({ method: 'GET', url: '/healthz' });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual({ status: 'ok' });
  });
});
