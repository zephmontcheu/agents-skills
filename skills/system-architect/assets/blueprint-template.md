# Architecture Blueprint: {{TITLE}}

- **Date:** {{DATE}}
- **Tier:** mvp | growth | scale
- **Domain:** saas | ai | both
- **Explanation Level:** beginner | medium | expert

<!-- If Explanation Level is beginner, add a "## Plain-English Summary & Key Terms" block here. Omit in medium/expert. -->

## 1. System Context & Constraints `[MVP+]`

- **Goal & Users:** [What the system does and who uses it]
- **Scale & Latency Targets:** [Current -> 10x checkpoints; `[ASSUMED]` if inferred]
- **Hard Constraints:** [Compliance, residency, budget, team size]
- **Brownfield Grounding:** [Existing stack, modules, and ADRs respected]

## 2. Topology & Component Boundaries `[MVP+]`

- **Chosen Topology:** [e.g., Modular Monolith (Postgres + Redis + S3)]
- **Module Map:**
  - `domain/` — pure business rules & port interfaces (no framework/ORM imports)
  - `application/` — use cases & orchestration
  - `infrastructure/` — DB adapters, queues, LLM/external clients
  - `interfaces/` — thin HTTP/UI/worker entrypoints

## 3. Capability-First API Contracts `[MVP+]`

| Capability / Endpoint | AuthN / AuthZ | Idempotency | Pagination / Async | Error & Rate-Limit Notes |
|---|---|---|---|---|
| `POST /...` | | | | |

- **Pipeline Order:** `Edge -> IP Rate Limit -> AuthN -> Tenant Rate Limit -> AuthZ -> Validation -> Domain`

## 4. Data Ownership & Consistency Matrix `[MVP+]`

| Entity / Store | Canonical Owner | Consistency | ID & Tenancy | Sync / Projection Mechanism |
|---|---|---|---|---|
| | PostgreSQL | Strong | UUIDv7 + `tenant_id` (RLS) | — |

- **Tenant Isolation Rule (Postgres RLS):** the app role neither owns the tables nor has `BYPASSRLS`; `FORCE ROW LEVEL SECURITY` is on; the tenant is set per transaction (`set_config(..., true)` / `SET LOCAL`), never with a plain `SET`.
- **Migration Rule:** Expand-and-Contract (`CONCURRENTLY`, `NOT VALID` -> `VALIDATE`, no blocking drops).

## 5. AI / Agent Control Loop & FinOps `[MVP+ if AI]`

- **Control Loop Tier:** [Deterministic | Single Structured Call | Deterministic Workflow | Single-Loop Agent | Multi-Agent]
- **KV-Cache Prompt Order:** `Stable Tool Schemas -> Static System Prompt -> Examples/Corpus -> Dynamic Tail`
- **Retrieval & Memory:** [Long-context+cache / Agentic search / Hybrid+rerank; embeddings as indexes only]
- **Security & Sandbox:** [Untrusted data boundary, credential isolation, code sandbox]
- **Resource Ceilings & Fallbacks:** [`max_steps`, timeout, per-tenant token cap, `retry -> fallback model -> deterministic degradation`]

## 6. Failure Modes & Degradation Table `[GROWTH+]`

| Dependency / Component | Failure Mode | Blast Radius | Detection | Graceful Degradation / Recovery |
|---|---|---|---|---|
| | | | | |

## 7. Eight-Question Operational Readiness Gate `[GROWTH+]`

| Question | Answer |
|---|---|
| 1. Monitored (SLIs, low-cardinality metrics) | |
| 2. Deployed (zero-downtime, feature flags) | |
| 3. Rolled back | |
| 4. Tested (contract, integration, evals) | |
| 5. Fails (timeouts, circuit breakers, non-coupled liveness) | |
| 6. Recovers (DLQ replay, outbox, RPO/RTO) | |
| 7. Debugged (PII-free structured logs, correlation ID) | |
| 8. Upgraded (expand-contract, backwards-compatible API) | |

## 8. Scale & Rollout Plan `[SCALE]`

- **Tenancy / Isolation Deep Dive:** [Shared+RLS vs schema vs DB-per-tenant]
- **10x Cost & Capacity Curve:** [DB connections, queue depth, LLM token spend]
- **Rollout & Migration Strategy:** [Canary / strangler-fig / backfill plan]

## 9. Build Guardrails & Walking Skeleton `[MVP+]`

- **Inward Dependency Rule:** `UI/HTTP -> Application -> Domain <- Infrastructure`
- **Fitness Functions:** [`arch_cli.py boundary-check`, `dependency-cruiser` / `import-linter`]
- **Shared Rule:** Extract to `shared/` only at `>= 2` real consumers.
- **Walking Skeleton (First Vertical Slice):** [1 thin end-to-end slice validating the riskiest boundary + test + telemetry]
