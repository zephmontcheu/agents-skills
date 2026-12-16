# Full-Stack Web & SaaS Architecture Patterns

## 1. Default Stack & Evolution

- **Default Stack:** `PostgreSQL + Redis + Object Storage (S3 / R2)`. Most SaaS products never outgrow this trio.
- **Scaling Order:** Vertical scaling + query/index hygiene first -> read replicas / connection pooling -> stateless horizontal app scaling -> targeted extraction only at `>= 4/7` gate.
- **Single Source of Truth + Projections:** Every piece of data has one canonical owner (usually Postgres). Derived stores (Redis cache, search index, vector index, analytics warehouse) are **projections** kept in sync via **Transactional Outbox** or CDC—never dual-written blindly from request handlers.

---

## 2. API & Domain Contracts

- **Capability-First Endpoints:** Design around business intent (`POST /projects/{id}/archive`, `POST /invoices/{id}/void`), not raw DB-table CRUD (`PATCH /projects/{id} { status: "archived" }`).
- **Request Pipeline Order (Security-Critical):**
  `Edge / CDN -> IP/Global Rate Limiter -> AuthN -> Per-Tenant/User Rate Limiter -> Backend AuthZ -> Schema Validation -> Domain Use Case`
  The two limiters do different jobs. The IP/global one must run *before* AuthN and body parsing, or a flood of anonymous requests reaches password hashing and parsers. The per-tenant/user one needs the identity, so it runs right *after* AuthN; it never replaces the first.
- **Pagination:** Default to opaque **cursor pagination** with deterministic tie-breaker columns (`(created_at, id)`). Allow offset pagination only for bounded internal admin tables. Never return unbounded lists.
- **Structured Error Contract:** Use standard HTTP status codes + RFC 9457 Problem Details (or consistent JSON envelope) with: `code` (machine-readable, e.g., `RATE_LIMITED`), `message` (safe human text), `correlation_id`, and `retryable` (`boolean`).
- **Idempotency-Key State Machine (Money & State-Mutating Ops):**
  1. Client sends `Idempotency-Key` header.
  2. Store `(tenant_id, key, request_hash, status, response_payload, expires_at)`.
  3. Same key + different `request_hash` -> `422 Unprocessable Entity`.
  4. Same key + `in_flight` -> `409 Conflict` (with `Retry-After`).
  5. Same key + `completed` -> replay stored response without re-executing side effects.
- **Async Long Tasks:** Return `202 Accepted` + `job_id` + status/polling endpoint (or webhook/SSE).
- **Webhooks:** Verify HMAC signature over raw body + enforce timestamp tolerance window (e.g., `<= 5 min`) to block replay attacks + deduplicate by event ID.

---

## 3. Data & Zero-Downtime Migrations

- **Consistency-First Classification ("Can this ever be wrong?"):**
  - *Strong consistency required:* payments, wallets, inventory, auth/permissions, tenant quotas.
  - *Eventual consistency acceptable:* activity feeds, view counters, search/embedding projections, analytics.
  - Apply **PACELC**: even without partitions, decide whether normal operation favors latency or consistency.
- **IDs & Deletion:** Use `UUIDv7` or `ULID` in public APIs (prevents enumeration while preserving B-tree index locality). Use soft-delete (`deleted_at`) only when recovery, audit, or legal retention requires it; otherwise hard-delete or archive.
- **Multi-Tenancy Ladder:**
  1. *Shared table + `tenant_id` + Postgres RLS* (default for SaaS MVPs & growth).
  2. *Schema-per-tenant* (mid-market isolation; watch migration fan-out & connection pool limits).
  3. *DB-per-tenant* (strict regulatory/enterprise isolation).
  - **Invariant:** `tenant_id` comes strictly from verified session/token context on the server—never trust client-supplied tenant IDs.
  - **RLS isolates tenants only if all three conditions hold** (each failure is silent: queries succeed and return other tenants' rows):
    1. *The app connects as a role subject to policies.* Superusers and `BYPASSRLS` roles always skip them, and so does the table owner unless the table has `FORCE ROW LEVEL SECURITY`. Run migrations as the owner and the app as a separate role.
    2. *The tenant is set per transaction*, with `SET LOCAL` or, since `SET` accepts no bind parameters, `set_config(..., true)`. A plain `SET` stays on the pooled connection, so with PgBouncer in transaction mode the next tenant's request can inherit it.
    3. *The policy returns nothing when no tenant is set.*
    ```sql
    ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
    ALTER TABLE projects FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON projects
      USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid);

    BEGIN;
    SELECT set_config('app.current_tenant_id', $1, true);  -- true = this transaction only
    -- tenant queries
    COMMIT;
    ```
- **Expand-and-Contract Zero-Downtime Migrations:**
  - Never run blocking `ACCESS EXCLUSIVE` locks on hot tables in production.
  - Create indexes with `CREATE INDEX CONCURRENTLY`.
  - Add constraints with `NOT VALID`, then `VALIDATE CONSTRAINT`.
  - Column renames/splits: **Expand** (add new column, dual-write) -> **Backfill** (batched) -> **Switch reads** -> **Contract** (drop old column in a later deploy).
- **Connection Pooling:** Use PgBouncer / RDS Proxy in transaction mode for serverless or high-concurrency app tiers. Connections are then shared between requests, so session state such as a plain `SET` leaks from one to the next: use `SET LOCAL` / `set_config(..., true)` (see RLS above).

---

## 4. Caching, Async & Operational Readiness

- **Cache Contract (4 Mandatory Fields):** Measure before caching. Every cache requires:
  1. `TTL` (with jitter to avoid synchronized expiry)
  2. `Invalidation` trigger (event, versioned key, or bounded staleness)
  3. `Ownership` (which module owns writes/evictions)
  4. `Fallback` (safe origin read or graceful degradation if Redis is down)
  - Guard hot keys against **cache stampede** via singleflight/request coalescing, probabilistic early refresh, or negative caching for missing records.
- **Queue vs Durable Workflow Engine:**
  - *Simple Queue (BullMQ, SQS, pg-boss):* short-lived, single-step background jobs (emails, thumbnails, webhooks).
  - *Durable Workflow Engine (Temporal, Inngest, Trigger.dev):* multi-step processes spanning minutes/hours/days with retries, checkpoints, compensation, or human-in-the-loop approvals.
- **Transactional Outbox:** Write domain state + outbox event in the same DB transaction; a worker relays events to the broker. Outbox guarantees **at-least-once** delivery—consumers **must** maintain an idempotency/deduplication table.
- **Retries:** Exponential backoff **+ jitter** + **retry budgets** (to prevent retry storms). Retry transient network/`5xx`/`429` errors only; never retry `4xx` validation, auth, or business-rule errors.
- **Health Checks (Strict Separation):**
  - `liveness` (`/health/live`): process alive / not deadlocked **only**—zero external DB/Redis/API checks.
  - `readiness` (`/health/ready`): critical path ready to serve traffic; non-critical dependencies (search, LLM) degrade gracefully rather than failing readiness.
  - `diagnostics` (`/health/deps`): authenticated/internal deep dependency status.
- **8-Question Operational Readiness Gate:** Before shipping any major feature, answer:
  1. How is it **monitored**? (SLIs, low-cardinality metric labels)
  2. How is it **deployed**? (zero-downtime, feature flags decoupling deploy from release)
  3. How is it **rolled back**?
  4. How is it **tested**? (contract + integration + failure injection)
  5. How does it **fail**? (graceful degradation, timeouts, circuit breakers)
  6. How does it **recover**? (DLQ replay, outbox catch-up, RPO/RTO backups)
  7. How is it **debugged**? (structured PII-free logs + correlation/trace IDs)
  8. How is it **upgraded**? (expand-contract schema & API compatibility)

---

## 5. Auth & Security Invariants

- **AuthN / AuthZ:** Prefer managed AuthN (WorkOS, Clerk, Auth0, Supabase Auth, Better Auth) over rolling custom identity. Enforce AuthZ in backend domain logic—never trust frontend UI guards.
- **Authorization Models:** `RBAC` for role-based SaaS; `ABAC` for attribute/compliance policies; **ReBAC** (Zanzibar / OpenFGA / SpiceDB) when sharing graphs and fine-grained resource ownership dominate.
- **Credentials:** Hash passwords with `Argon2id` (or `bcrypt`/`scrypt`), never `SHA256`/`MD5` or reversible encryption. Store API keys as `(hash, prefix/id, scopes, expires_at, owner)`.
- **SSRF Defense:** When fetching user-supplied URLs, validate scheme/allowlist **and** block private/loopback/link-local IP ranges (`127.0.0.0/8`, `10.0.0.0/8`, `169.254.169.254`, IPv6 `::1`/`fc00::/7`) **after** DNS resolution (prevents DNS rebinding), and disable or re-validate HTTP redirects.
- **Browser Headers:** Enforce `HSTS`, strict `CSP` including `frame-ancestors` (superseding `X-Frame-Options`), and `HttpOnly`/`Secure`/`SameSite` cookies.
- **Audit, Compliance & Real-DB RLS Testing:** Write immutable append-only audit logs for sensitive state changes; support GDPR deletion/crypto-shredding for PII; test Postgres RLS policies, connected as the app role rather than the owner, against real ephemeral Postgres (e.g., Testcontainers), never SQLite or in-memory mocks.

---

## 6. Real-Time Streaming & Direct-to-Storage Uploads

- **Streaming & Real-Time:** Default to **SSE** for unidirectional AI/status streams; use **WebSockets** only for bidirectional low-latency collaboration. Account for serverless function execution timeouts and scale fan-out via Redis Pub/Sub or managed realtime channels.
- **Direct-to-Storage Uploads:** Never proxy large user uploads through app servers. Issue short-lived S3/R2 **presigned URLs** with strict `Content-Type`/size limits, store metadata in Postgres, and run async AV/OCR scanning before marking files ready.
