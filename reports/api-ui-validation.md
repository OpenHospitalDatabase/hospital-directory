# API and UI validation

Verified on 2026-07-26 against the isolated Beijing development database.

## API

- Service list rejected a missing Bearer API Key with HTTP 401.
- A generated `hospitals:read` key returned the original 30 active sample hospitals.
- Revoking that key immediately changed the same request to HTTP 401.
- Service key plaintext was returned only by the create response; list responses
  exposed only the non-secret prefix and lifecycle metadata.
- Admin list rejected a missing API key and accepted the configured test key.
- Admin create wrote the hospital, relations, provenance and audit event.
- Detail responses returned an ETag derived from the record version.
- Patch incremented the record version.
- A stale If-Match value was rejected with HTTP 412.
- Delete performed a soft delete and public detail then returned HTTP 404.
- Every temporary acceptance record and its orphaned test evidence was removed.

## Web

- Desktop viewport: 1440 x 960.
- Mobile viewport: 390 x 844.
- Connected the Admin API using session-only credentials.
- Verified overview metrics, list filtering and hospital detail.
- Created and edited a temporary hospital through the shadcn form.
- Verified provenance cards and soft-delete confirmation.
- Verified the mobile sidebar.
- Verified API usage documentation, wrapped request and response examples,
  service key creation, one-time display, copy and revoke interactions.
- Verified desktop and 390px mobile layouts had no page-level horizontal overflow.
- No unexpected browser console errors or failed requests remained.

The database returned to 30 active hospitals with no test audit events after
cleanup.
