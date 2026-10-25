# INT-01 — Intake authentication core

Signed protocol: lowercase headers x-key-id, x-project-id, x-timestamp (Unix seconds), x-nonce (16–128 URL-safe characters), x-signature (64 lowercase hex characters). Sign UTF-8 intake-v1 + newline + key ID + newline + project ID + newline + timestamp + newline + nonce + newline, then exact raw body bytes using HMAC-SHA256. Inject at least 32 random secret bytes from protected configuration; test fixtures are not secrets for deployment.

Envelope has exactly event_id, event_type, schema_version=1 and payload object. Defaults: 256 KiB body limit, five-minute freshness window, 60 authenticated requests/key/fixed minute. Principal and project come from trusted key configuration. Never treat payload instructions or authority claims as authorization.

Result verified_not_persisted is not a durable acceptance receipt. Reserve nonce after checks. Retry a failed persistence operation with a fresh nonce/signature and the same event ID/body; DB_INTEGRATION must provide event deduplication and atomic initial jobs. Raw body SHA-256 is not canonical JSON hashing.

SQLite guard needs protected persistent local storage, one connection per thread and the same file for local processes. Multi-host deployment requires a shared backend. Key rotation uses new IDs; remove revoked IDs. Do not log secrets/signatures/private bodies. At the future HTTP edge enforce TLS, reject duplicate headers, cap bytes while streaming, apply unauthenticated rate limits and normalize header names.

Production register remains missing intentionally until HTTP integration, deployment keys, durable event acceptance and security review exist. No services or secrets provisioned. This change implements the library boundary, not production ingress.
