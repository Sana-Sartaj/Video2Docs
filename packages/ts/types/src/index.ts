/**
 * Cross-cutting type helpers shared between `web` and `bff`. Entity-specific
 * request/response DTOs land here as each service in IMPLEMENTATION_ROADMAP.md
 * is implemented — intentionally not pre-populated now, since guessing API
 * shapes ahead of the owning service would just be rework later.
 */

/** Nominal typing so e.g. a UserId can't be passed where a SourceItemId is expected. */
export type Brand<T, B extends string> = T & { readonly __brand: B };

export type UserId = Brand<string, 'UserId'>;
export type SourceItemId = Brand<string, 'SourceItemId'>;
export type WorkspaceId = Brand<string, 'WorkspaceId'>;
