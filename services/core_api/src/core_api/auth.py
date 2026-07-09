"""Internal authentication for core_api (BLUEPRINT.md Sections 1 and 4.15).

core_api is never exposed publicly — the BFF is the only public door and
performs end-user (Clerk JWT) verification. Requests arriving here must
carry a shared internal service token plus the already-verified user
identity forwarded by the BFF:

    X-Internal-Token: <INTERNAL_API_TOKEN>
    X-User-Id:        <internal users.id UUID>

Module routers protect themselves with `Depends(get_auth_context)`.
"""

import hmac
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status

from core_api.config import Settings, get_settings


@dataclass(frozen=True)
class AuthContext:
    user_id: UUID


def get_auth_context(
    settings: Annotated[Settings, Depends(get_settings)],
    x_internal_token: Annotated[str | None, Header()] = None,
    x_user_id: Annotated[str | None, Header()] = None,
) -> AuthContext:
    if not settings.internal_api_token:
        # Fail closed on misconfiguration — never fall back to unauthenticated.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="internal auth is not configured",
        )

    if not x_internal_token or not hmac.compare_digest(
        x_internal_token, settings.internal_api_token
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid internal token",
        )

    if not x_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="missing user identity",
        )
    try:
        user_id = UUID(x_user_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="malformed user identity",
        ) from exc

    return AuthContext(user_id=user_id)
