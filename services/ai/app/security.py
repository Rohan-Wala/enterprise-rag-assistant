import secrets

from fastapi import Depends, Header, HTTPException, status

from .config import Settings, get_settings


def require_service_token(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    """Only the Next.js server may call protected endpoints.

    The browser never talks to this service directly, and tenant/user identity
    will be passed by Next.js after it has verified the session (Phase 5).
    """
    expected = settings.ai_service_token
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service token is not configured",
        )

    scheme, _, supplied = (authorization or "").partition(" ")
    valid = scheme.lower() == "bearer" and secrets.compare_digest(
        supplied.encode(), expected.encode()
    )
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing service token",
            headers={"WWW-Authenticate": "Bearer"},
        )
