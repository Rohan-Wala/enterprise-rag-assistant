import "server-only";

// Phase 2 has no login yet, so every request runs as one fixed development user in one
// fixed development organization. The AI service already scopes every query by organization.
// Phase 5 replaces this function with the identity from the verified session, and nothing
// else in the request path needs to change.
const DEV_ORG_ID = "00000000-0000-4000-8000-000000000001";
const DEV_USER_ID = "00000000-0000-4000-8000-0000000000a1";

export function identityHeaders(): Record<string, string> {
  return { "X-Org-Id": DEV_ORG_ID, "X-User-Id": DEV_USER_ID };
}
