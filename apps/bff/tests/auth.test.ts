import Fastify from 'fastify';
import { createLocalJWKSet, exportJWK, generateKeyPair, SignJWT } from 'jose';
import { beforeAll, describe, expect, it } from 'vitest';

import { makeRequireAuth } from '../src/middleware/auth.js';

const ISSUER = 'https://issuer.test';

async function buildHarness() {
  const { publicKey, privateKey } = await generateKeyPair('RS256');
  const jwk = await exportJWK(publicKey);
  const getKey = createLocalJWKSet({ keys: [{ ...jwk, alg: 'RS256', use: 'sig' }] });

  const app = Fastify();
  app.get('/me', { preHandler: makeRequireAuth({ getKey, issuer: ISSUER }) }, async (request) => ({
    userId: request.auth?.userId,
  }));

  const sign = (claims: { sub?: string; issuer?: string; expired?: boolean }) => {
    const jwt = new SignJWT({})
      .setProtectedHeader({ alg: 'RS256' })
      .setIssuer(claims.issuer ?? ISSUER)
      .setIssuedAt()
      .setExpirationTime(claims.expired ? '-1h' : '1h');
    if (claims.sub) jwt.setSubject(claims.sub);
    return jwt.sign(privateKey);
  };

  return { app, sign };
}

describe('requireAuth middleware', () => {
  let harness: Awaited<ReturnType<typeof buildHarness>>;

  beforeAll(async () => {
    harness = await buildHarness();
  });

  it('accepts a valid token and exposes the subject', async () => {
    const token = await harness.sign({ sub: 'user_123' });
    const response = await harness.app.inject({
      method: 'GET',
      url: '/me',
      headers: { authorization: `Bearer ${token}` },
    });
    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual({ userId: 'user_123' });
  });

  it('rejects a missing token', async () => {
    const response = await harness.app.inject({ method: 'GET', url: '/me' });
    expect(response.statusCode).toBe(401);
  });

  it('rejects an expired token', async () => {
    const token = await harness.sign({ sub: 'user_123', expired: true });
    const response = await harness.app.inject({
      method: 'GET',
      url: '/me',
      headers: { authorization: `Bearer ${token}` },
    });
    expect(response.statusCode).toBe(401);
  });

  it('rejects a wrong issuer', async () => {
    const token = await harness.sign({ sub: 'user_123', issuer: 'https://evil.test' });
    const response = await harness.app.inject({
      method: 'GET',
      url: '/me',
      headers: { authorization: `Bearer ${token}` },
    });
    expect(response.statusCode).toBe(401);
  });

  it('rejects a token without a subject', async () => {
    const token = await harness.sign({});
    const response = await harness.app.inject({
      method: 'GET',
      url: '/me',
      headers: { authorization: `Bearer ${token}` },
    });
    expect(response.statusCode).toBe(401);
  });

  it('rejects garbage tokens', async () => {
    const response = await harness.app.inject({
      method: 'GET',
      url: '/me',
      headers: { authorization: 'Bearer not.a.jwt' },
    });
    expect(response.statusCode).toBe(401);
  });
});
