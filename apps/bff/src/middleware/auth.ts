/**
 * End-user authentication for the BFF — the only public door (BLUEPRINT.md §4.15).
 *
 * Verifies a Bearer JWT against the auth provider's JWKS (Clerk in
 * production: CLERK_JWKS_URL + CLERK_ISSUER). Provider-agnostic on purpose:
 * verification is standard OIDC JWT + JWKS, so tests inject a local key set
 * and no test ever calls Clerk.
 *
 * On success the request gains `request.auth = { userId }` (the provider's
 * subject). Mapping provider subject → internal users.id happens in the
 * identity module (feature work), not here.
 */
import type { FastifyReply, FastifyRequest, preHandlerAsyncHookHandler } from 'fastify';
import { createRemoteJWKSet, jwtVerify, type JWTVerifyGetKey } from 'jose';

export interface AuthUser {
  userId: string;
}

declare module 'fastify' {
  interface FastifyRequest {
    auth?: AuthUser;
  }
}

export interface AuthOptions {
  /** Key resolver — createRemoteJWKSet(new URL(jwksUrl)) in production, a local key set in tests. */
  getKey: JWTVerifyGetKey;
  issuer: string;
  audience?: string;
}

export function remoteKeySet(jwksUrl: string): JWTVerifyGetKey {
  return createRemoteJWKSet(new URL(jwksUrl));
}

export function makeRequireAuth(options: AuthOptions): preHandlerAsyncHookHandler {
  return async (request: FastifyRequest, reply: FastifyReply) => {
    const header = request.headers.authorization;
    if (!header?.startsWith('Bearer ')) {
      return reply.code(401).send({ error: 'missing bearer token' });
    }

    const token = header.slice('Bearer '.length);
    try {
      const { payload } = await jwtVerify(token, options.getKey, {
        issuer: options.issuer,
        audience: options.audience,
      });
      if (!payload.sub) {
        return reply.code(401).send({ error: 'token has no subject' });
      }
      request.auth = { userId: payload.sub };
    } catch {
      return reply.code(401).send({ error: 'invalid token' });
    }
  };
}
