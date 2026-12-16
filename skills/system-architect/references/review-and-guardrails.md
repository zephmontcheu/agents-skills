# Review Criteria, Adversarial Lenses & Build Guardrails

## 1. Anchored Check IDs

Every finding in `guard` mode must cite a **Check ID**, **Severity** (`BLOCKER`, `HIGH`, `CHOICE`), and exact **`file:line` or quoted section**.

### Architecture & Boundaries (`A`)
- **`A1` [HIGH]:** Unjustified service split (`< 4/7` microservice gate) or premature distributed sprawl for current tier.
- **`A2` [BLOCKER]:** Circular module dependency detected in codebase or proposed module graph. Type-only imports (`import type`, `if TYPE_CHECKING:`) do not count: they disappear at runtime.
- **`A3` [BLOCKER]:** Inward-dependency violation (`domain/` importing infrastructure, ORM, HTTP framework, or UI).
- **`A4` [CHOICE/HIGH]:** Premature `shared/` extraction (`< 2` consumers) or speculative over-abstraction.
- **`A5` [HIGH]:** Unbounded change blast radius (single change ripples across unrelated modules/DBs/teams).
- **`A6` [HIGH]:** Missing migration / exit strategy for a One-Way Door or high-lock-in dependency.
- **`A7` [HIGH/BLOCKER]:** Oversized god file (`> 500` lines `HIGH`; `> 1000` lines `BLOCKER`). Generated files are exempt.
- **`A8` [HIGH]:** Brownfield conflict—proposal ignores existing repo stack/ADRs without a migration plan.

### Data & API (`D`)
- **`D1` [HIGH]:** DB-table CRUD leak instead of intent-revealing domain capability endpoints.
- **`D2` [BLOCKER]:** Missing `Idempotency-Key` state machine on payment or state-mutating endpoints.
- **`D3` [HIGH]:** Unbounded list endpoint or missing cursor pagination with stable tie-breakers.
- **`D4` [BLOCKER]:** Missing multi-tenant isolation or trusting client-supplied `tenant_id` instead of verified session context. Also when RLS exists but does not apply: the app connects as table owner (without `FORCE ROW LEVEL SECURITY`), superuser, or `BYPASSRLS` role, or sets the tenant with a plain `SET` behind a transaction-mode pooler.
- **`D5` [BLOCKER]:** Destructive or table-locking schema migration lacking Expand-and-Contract / `CONCURRENTLY`.
- **`D6` [HIGH]:** Dual-write to derived stores (search/cache/vector) without Outbox/CDC, or Outbox consumer missing deduplication.
- **`D7` [HIGH]:** Cache missing 4-part contract (`TTL + invalidation + ownership + fallback`) or exposed to cache stampede.
- **`D8` [HIGH]:** Multi-step long-running workflow crammed into an HTTP request or stateless queue instead of a durable workflow engine.

### Security (`S`)
- **`S1` [BLOCKER]:** No IP/global rate limit *before* AuthN and heavy payload validation. A per-tenant/user limit after AuthN is expected, but does not replace it.
- **`S2` [BLOCKER]:** Authorization enforced only in frontend UI or missing backend resource-ownership check.
- **`S3` [BLOCKER]:** Passwords stored with encryption or fast hashes instead of `Argon2id` / `bcrypt` / `scrypt`.
- **`S4` [BLOCKER]:** User-supplied URL fetch (SSRF risk) lacking post-DNS private/link-local IP blocking and redirect checks.
- **`S5` [BLOCKER]:** Secrets/credentials exposed in source code, logs, or LLM prompt/context.
- **`S6` [HIGH]:** Webhook receiver missing HMAC signature verification or timestamp replay window.

### AI & Agents (`AI`)
- **`AI1` [HIGH]:** LLM/agent loop used where deterministic code, SQL, or a single structured call suffices.
- **`AI2` [HIGH]:** KV-cache-busting prompt layout (dynamic data before static prefix, or tool list changing mid-session) or rigid outdated Planner/Executor split.
- **`AI3` [BLOCKER]:** Untrusted retrieved/web/MCP output allowed to trigger privileged actions without validation or approval.
- **`AI4` [BLOCKER]:** Unbounded agent loop lacking `max_steps`, timeouts, or per-tenant token/cost ceilings.
- **`AI5` [BLOCKER]:** LLM-generated code or SQL executed unsandboxed or without deterministic validation.
- **`AI6` [HIGH]:** Missing evaluation baseline/regression gate or missing isolation from core SaaS billing/auth paths.

### Operations & Cost (`O`)
- **`O1` [BLOCKER]:** Liveness probe coupled to external dependencies (DB, Redis, third-party APIs, LLMs).
- **`O2` [HIGH]:** Retries lacking backoff + jitter + retry budget, or retrying non-transient `4xx` errors.
- **`O3` [HIGH]:** Missing answers to the 8-question Operational Readiness Gate (for `growth`/`scale` tiers).
- **`O4` [HIGH]:** Super-linear cost curve at 10x traffic with no cap or degradation plan.
- **`O5` [HIGH]:** PII/secrets in logs or unbounded high-cardinality metric labels (`user_id`, `request_id`).
- **`O6` [HIGH]:** Risky release lacking feature flag (`deploy != release`) or tested rollback path.

---

## 2. Three Isolated Adversarial Reviewer Lenses

In `guard` mode, spawn **3 independent subagents in parallel** (with fresh context; never let reviewers see each other's notes). Give each ONLY the target proposal/diff/scan summary, the brief, and its assigned Check IDs. Each reviewer replies in **<= 150 words** with findings citing `Check ID` + `file:line` or exact quote:

1. **Failure & Ops Skeptic:** Focus on `O1–O6`, `AI5–AI6`, `D5–D8`. Ask: *What breaks at 10x load, during a partial dependency outage, or on a bad deploy/migration?*
2. **Boundary & Security Adversary:** Focus on `A1–A8`, `D1–D4`, `S1–S6`, `AI3–AI4`. Ask: *Where can a malicious tenant/input bypass isolation, or where does a single change cause cascading coupling?*
3. **Simplicity & Deletion Advocate:** Focus on `A1`, `A4`, `AI1–AI2`, and `references/decision-rubrics.md` Myths. Ask: *What service, queue, abstraction, or LLM call can be deleted right now without losing user value?*

**Portable Fallback (when subagents are unavailable):** Execute each lens sequentially as a separate unrevised pass, recording each pass before starting the next. State explicitly in the final report that reviews were **not context-isolated**.

---

## 3. Verdict Rubric

For a PR or diff, only findings in changed files count. List older problems separately: they should not block a change that does not touch them. Mark a finding that has been fixed as `BLOCKER (resolved)` or `HIGH (resolved)` in the Severity column.

- **`NO-GO`:** `>= 1` unresolved `BLOCKER` finding.
- **`CONDITIONAL-GO`:** `0` `BLOCKER`s, and `>= 1` unresolved `HIGH` finding. Each one needs an owner and a mitigation plan before launch. If either is unknown, write `unassigned` in the Owner column and make naming it the first condition: the verdict stays `CONDITIONAL-GO`, and launch waits until it is settled.
- **`GO`:** `0` `BLOCKER`s and `0` unresolved `HIGH` findings (`CHOICE` items documented).

---

## 4. Build Guardrails & Fitness Functions

- **Inward Dependency Rule:**
  `UI / HTTP / Workers -> Application (Use Cases) -> Domain (Entities & Ports) <- Infrastructure (Adapters / DB / SDKs)`
  Framework routers (Next.js `app/`, FastAPI routers) stay thin: parse/validate transport input, call an Application use case, format response. Business rules live in `Domain`/`Application`, never in route handlers or ORM models.
- **Automated Fitness Functions:**
  - **TypeScript/JS:** `dependency-cruiser` (forbid `domain/** -> infra/**`, forbid circular deps) or `eslint-plugin-boundaries`.
  - **Python:** `import-linter` contracts (`forbidden` / `layers` enforcing `domain` independence) + `arch_cli.py boundary-check`.
- **Walking Skeleton / Vertical Slice:** Before building 10 features horizontally, ship **one thin end-to-end slice** (UI/API -> Application -> Domain -> real DB/AI tool -> test + telemetry) to validate boundaries, latency, and deploy pipeline early.
