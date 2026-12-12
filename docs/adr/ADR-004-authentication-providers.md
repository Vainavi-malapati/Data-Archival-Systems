# ADR-004: Pluggable authentication with local and Cognito providers

- Status: Accepted
- Date: 2026-12-12

## Context

Local mode must run without AWS, while the deployed system must use Amazon Cognito.

## Decision

Define an `AuthProvider` interface with two implementations:

- **Local:** Argon2id (`argon2-cffi`), opaque random session IDs stored server-side, `HttpOnly; Secure; SameSite=Strict` cookies, CSRF token, login rate limit.
- **Cognito:** Hosted UI, authorization code with PKCE, server-side code exchange, JWT validation against the user pool JWKS (`PyJWT`), and a server-side session. Tokens are never stored in `localStorage`.

Roles (`administrator`, `viewer`) are stored in PostgreSQL and enforced by a FastAPI dependency. Dev accounts carry `is_dev_account=true` and are refused when `APP_ENV` is `staging` or `production` (SEC-CFG-003).

## Consequences

- The same authorisation tests cover both providers.
- Two code paths need maintenance. The Cognito path is tested with signed test JWTs and a local JWKS.
