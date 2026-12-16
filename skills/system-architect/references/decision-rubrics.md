# Decision Rubrics & Proportionality

## 1. Proportionality Tier Matrix

Match ceremony and infrastructure complexity to the stage of the system:

| Tier | Typical Context | Required Artifacts | Allowed Topology Default | Review Rigor |
|---|---|---|---|---|
| `mvp` | Pre-PMF, prototype, small team (1–5), low traffic | 1-page Architecture Brief + 1–2 One-Way-Door ADRs + Walking Skeleton | Single repo, single deployment, single Postgres DB (+ Redis/S3 only if needed) | Lightweight guardrail check (`boundary-check` + core `BLOCKER`s) |
| `growth` | Active users/revenue, team 5–20, multi-feature SaaS or prod AI | Full Blueprint + Capability API & Data Matrices + Failure Table + 8-Q Ops Gate | Modular monolith; background worker / durable workflow engine if async needed | Full 3-lens `guard` review on major features & one-way doors |
| `scale` | High throughput, enterprise compliance, multiple teams | Growth artifacts + Tenancy/Isolation deep dive + 10x Cost/Capacity curves + Rollout/Migration plan | Modular monolith or justified service split (`>= 4/7` gate) | Mandatory 3-lens `guard` review + fitness functions in CI |

---

## 2. Two-Way vs One-Way Door Classification

| Door Type | Examples | Decision Protocol |
|---|---|---|
| **Two-Way Door** (cheap to reverse locally) | Internal module helper, UI state library, caching TTL tuning, feature flag, swapping an adapter behind a port interface | Pick the simplest option, document briefly in PR/blueprint, move on. |
| **One-Way Door** (expensive/risky to reverse) | Primary database engine, multi-tenancy model, auth/identity provider boundary, public API contract/versioning, monolith-to-service split, AI agent control-loop & sandbox boundary | **Mandatory Option A / B / C** + all **8 trade-off facets** + ADR via `arch_cli.py adr-new`. |

---

## 3. Anti-Anchoring Protocol (Option A / B / C)

Never approve your first architectural idea on a One-Way Door. Always compare:
- **Option A — Simplest / Default:** Minimum moving parts using existing stack or `PostgreSQL + Redis + S3`.
- **Option B — Balanced / Incremental:** Addresses the specific bottleneck without introducing distributed sprawl.
- **Option C — Specialized / Ambitious:** Dedicated engine, service split, or multi-agent topology.

Evaluate every option across all **8 mandatory trade-off facets**:
1. **Why:** Concrete requirement driving this option.
2. **Advantages:** Measurable benefits for this workload.
3. **Disadvantages:** Concrete downsides and friction.
4. **Hidden complexity:** Non-obvious failure modes, sync bugs, or edge cases.
5. **Operational burden:** On-call, monitoring, upgrades, backups, and cognitive load.
6. **Scaling limits:** Where this option breaks (`100 / 10k / 1M` users or `10M / 100M` rows / `10x` token spend).
7. **Migration / Exit strategy:** How to move off this choice later without a full rewrite.
8. **Alternatives:** What else was considered and why it was rejected.

---

## 4. Falsifiable Thresholds

- **Microservice Extraction Gate (`>= 4 / 7`):** Default to a modular monolith. Extract a separate service **only** if at least 4 of 7 are YES:
  1. Independent deployment cadence is blocked by release coupling.
  2. Scaling profile differs by >= 10x (e.g., CPU-heavy media/inference vs CRUD API).
  3. A distinct owning team (> 6–8 engineers) owns its lifecycle end-to-end.
  4. Incompatible runtime/language requirement cannot run cleanly as a worker.
  5. Distinct data lifecycle, retention, or compliance boundary requires physical isolation.
  6. Distinct SLA/availability tier (e.g., 99.99% billing vs 99% internal analytics).
  7. Blast-radius / failure isolation cannot be achieved with process/queue bulkheads.
- **Shared Module Gate (`>= 2` consumers):** Never extract code into `shared/` or `packages/common/` for a single consumer. Wait until at least 2 distinct modules need the exact same abstraction.
- **Scale Stress-Test Checkpoints:** Always test designs against concrete inflections:
  - Users/Tenants: `100` -> `10k` -> `1M`
  - Data/Throughput: `10M` -> `100M+` rows, peak write TPS, DB connection count vs pool limit
  - AI Workloads: `10x` request volume token spend, P95 tool latency, context-window saturation

---

## 5. Architecture Myths Not to Repeat

| Myth | Reality / Correct Rule |
|---|---|
| "Always wrap ORMs in a generic Repository Pattern" | Thin repository wrappers over SQL/ORMs often cause N+1 queries and leaky abstractions. Use domain-oriented queries/adapters where they add isolation value, not boilerplate everywhere. |
| "Every client (web/mobile) needs a separate BFF from day 1" | Premature BFFs double API maintenance. Add a BFF only when client payload shapes, auth flows, or aggregation needs genuinely diverge. |
| "Default to an 8-folder enterprise monorepo for any project" | Start with a single app/repo structure aligned to your framework; expand to `apps/` + `packages/` when multiple deployables share code. |
| "Relational DBs have no poor-fit workloads" | Postgres excels for most SaaS, but avoid it for petabyte OLAP, ultra-high-ingest IoT telemetry, or global active-active multi-region writes. |
| "Prompt caching works regardless of prompt order" | KV-cache hits are **prefix-based**. Putting dynamic goal/memory/RAG docs before static tools/system/examples busts the cache on every turn. |
| "Liveness probes must fail when Postgres/Redis/LLMs are down" | Coupling liveness to external dependencies triggers cascading Kubernetes restart loops. Liveness checks process health only; readiness checks critical path. |
| "Passwords should be encrypted" | Passwords must use one-way adaptive **hashing** (`Argon2id`, `bcrypt`, `scrypt`), never reversible encryption. |
| "Rate limiting runs after AuthN and payload validation" | Unauthenticated volumetric traffic must be rate-limited by IP *before* expensive auth hashing and body parsing. Per-tenant/user limits then run after AuthN, because they need the identity. |
