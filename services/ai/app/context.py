from dataclasses import dataclass
from uuid import UUID

from fastapi import Header


@dataclass(frozen=True)
class RequestContext:
    org_id: UUID
    user_id: UUID


def get_context(x_org_id: UUID = Header(), x_user_id: UUID = Header()) -> RequestContext:
    """Tenant and user identity for this request.

    Only the Next.js server may call this service (the service token proves it), and Next.js
    sets these headers after authenticating the user. Until Phase 5 adds real login, Next.js
    sends a fixed development identity. The browser can never set these values itself.
    """
    return RequestContext(org_id=x_org_id, user_id=x_user_id)
