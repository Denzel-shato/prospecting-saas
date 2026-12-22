# ProspectR cloud migration

Status: preparation branch only. No production deployment or data movement has occurred.

## Target architecture

- Vercel: static Vite/React frontend.
- Oracle Cloud VM: persistent FastAPI service, SQLite workspace, Gmail delivery worker, mailbox sync and Spectre API proxy.
- HTTPS reverse proxy: Caddy on the existing VM, with a dedicated API hostname.
- Browser: same-origin API calls through Vercel rewrites, or a deliberately configured API origin with strict CORS and CSRF protection.
- Secrets: remain on the VM in owner-readable files or environment configuration; never enter Git, Vercel frontend variables, browser storage, or build output.

## Non-negotiable safety requirements

1. Keep the existing Mac installation and database unchanged until cloud cutover is verified.
2. Do not run the local and cloud Gmail dispatch workers at the same time.
3. Back up the workspace SQLite database, pilot delivery database, suppression ledger, OAuth client configuration, Gmail token and mailbox-reader token before migration. Keep backups private and encrypted.
4. Preserve all sent/attempted recipients, queued jobs, opt-outs and suppression records. Never initialize a fresh delivery ledger to bypass history.
5. Keep the application owner-only. The current server is loopback-only and has no login; it must not be exposed publicly as-is.
6. Add authentication, secure session cookies, CSRF protection, trusted proxy/host configuration, rate limiting and HTTPS before public routing.
7. Validate the exact saved drafts, recipient eligibility, sending quota, Gmail connection and suppression behavior before enabling the cloud worker.
8. Use a single active delivery worker. Pause local dispatch before enabling cloud dispatch.

## Migration stages

### Stage 0 — Repository and runtime audit
- Confirm current source branch, frontend build, backend startup and data paths.
- Identify every persistent database, credential, token and background task.
- Confirm the existing Oracle VM's memory, disk, services and Caddy configuration.
- Confirm Vercel project ownership, plan and deployment settings.

### Stage 1 — Cloud-safe application configuration
- [x] Add environment-driven Vite API proxy configuration for development.
- [x] Add a development-only backend-connected marker so Vite uses the FastAPI workspace instead of browser localStorage.
- [x] Allow explicitly configured frontend origins for JSON API writes.
- [ ] Add production Vercel rewrite configuration and verify forwarded host/origin behavior.
- [x] Add owner login/logout endpoints with scrypt password verification, hashed random session tokens, 12-hour expiry and login throttling.
- [x] Protect API endpoints behind the owner session and enforce exact Origin checks on writes.
- [x] Add an owner sign-in screen and sign-out control.
- [x] Add tests for session expiry and password hashing.
- Add environment-driven production API routing.
- Add production host and forwarded-header handling.
- Add owner authentication and CSRF protections.
- Add health/readiness endpoints without exposing secrets.
- Keep SQLite on persistent VM storage and enable backups; do not put it in Vercel functions or ephemeral storage.

### Stage 2 — Oracle deployment
- Deploy the backend behind Caddy and HTTPS on a dedicated API hostname.
- Configure a persistent service manager and restricted filesystem permissions.
- Keep delivery worker disabled until data and OAuth are validated.

### Stage 3 — Data and identity migration
- Stop local writers and dispatch.
- Take verified backups and checksums.
- Transfer workspace DB, delivery ledger, suppression ledger and OAuth material securely.
- Verify counts, integrity, recipient history and opt-outs before cloud operation.

### Stage 4 — Vercel frontend
- Deploy the static Vite build.
- Configure API routing to the Oracle service.
- Verify owner-only access, same-origin/CSRF behavior and all app routes.

### Stage 5 — Controlled cutover
- Test research exclusions, draft editing, Spectre, Gmail connection, inbox sync, single send, batch send, opt-out suppression and scheduled jobs with sending disabled or safe test recipients.
- Enable exactly one cloud worker only after explicit confirmation.
- Keep the Mac backup intact for rollback.

## Approved configuration

Owner approved prospectr.denzelshato.com, prospectr-api.denzelshato.com and private single-owner access. Use same-origin Vercel API rewrites as the preferred design; backend must independently authenticate requests. No public deployment until authentication and CSRF tests pass.

## Current implementation note

The migration branch contains Vite proxying, backend-connected development mode, trusted-origin checks, owner login/logout, signed-by-randomness opaque session cookies stored by hash, session expiry, login throttling, and a sign-in screen. The password is configured through the server environment and verified with scrypt; it is never stored in the workspace database. Writes require JSON content type and an exact allowed Origin. These controls are an initial implementation, not yet a security-reviewed production release. Add production reverse-proxy configuration, forwarded-host validation, explicit CSRF tests, secure secret provisioning and integration tests before exposing the backend.

## Remaining prerequisites

- Confirm Vercel account/project and whether the intended plan supports the required deployment.
- Verify Oracle VM resources and existing n8n/Caddy configuration before installing anything.
