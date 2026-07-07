class AppError(Exception):
    """Base class for all application-raised errors.

    Services should raise a subclass of this rather than a bare Exception so
    the BFF/API layer can map error types to HTTP status codes consistently
    once that mapping is implemented as a feature.
    """


class NotFoundError(AppError):
    """Raised when a requested entity does not exist."""


class ValidationError(AppError):
    """Raised when input fails domain validation."""


class PermissionDeniedError(AppError):
    """Raised when the acting user is not authorized for the requested action."""


class QuotaExceededError(AppError):
    """Raised when a plan's usage quota would be exceeded by the requested operation.

    See DATABASE.md Section 2.6 (Billing & Entitlement) and PRD.md Section 16,
    item 7 — this exists because quota enforcement is usage-metered, not
    item-metered, and needs its own distinguishable error type.
    """
