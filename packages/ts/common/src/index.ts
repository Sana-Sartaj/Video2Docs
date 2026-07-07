/**
 * Shared, domain-agnostic utilities used by both `web` and `bff`.
 * Nothing here encodes product behavior — see IMPLEMENTATION_ROADMAP.md
 * Tier 0 for why this exists as its own package rather than being
 * duplicated per app.
 */

export class ApiError extends Error {
  constructor(
    public readonly statusCode: number,
    message: string,
    public readonly code?: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
}

export type Result<T, E = ApiError> = { ok: true; value: T } | { ok: false; error: E };

export function ok<T>(value: T): Result<T, never> {
  return { ok: true, value };
}

export function err<E>(error: E): Result<never, E> {
  return { ok: false, error };
}
