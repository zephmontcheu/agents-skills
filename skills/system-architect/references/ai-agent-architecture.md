# AI Apps & Agent Architecture Patterns

## 1. Core Principle

> "The best AI call is often no AI call."

Design **deterministic systems around probabilistic models**: the application owns state, permissions, persistence, and budgets; the LLM performs bounded reasoning and synthesis.

---

## 2. Control-Loop Selection Ladder

Always pick the **lowest** tier on this ladder that solves the problem reliably:

1. **Deterministic Code / Rules / SQL:** Use when logic is well-defined, auditable, or latency/cost-sensitive.
2. **Single Structured-Output LLM Call:** Classification, extraction, or summarization using constrained JSON Schema decoding.
3. **Deterministic Workflow (Chaining / Routing / Parallelization):** Fixed orchestration in code or a durable workflow engine (Temporal, Inngest, Trigger.dev) with explicit retries and schemas between steps.
4. **Single-Loop Interleaved Agent:** One reasoning loop with tool calls where next steps depend on intermediate tool outputs. **Prefer this over rigid 2023 Planner/Executor/Critic multi-role splits**—upfront plans go stale after the first tool output and multi-role handoffs inflate latency and token cost.
5. **Multi-Agent Orchestration:** Use **only** when distinct context isolation, separate tool/permission boundaries, or true parallel exploration justifies coordination overhead. Agents exchange **compact goals, structured state, and file/artifact pointers**—never raw full conversation transcripts.

---

## 3. Prefix-Stable KV Prompt Caching & Context Hygiene

Provider KV-caches (Anthropic, OpenAI, Gemini) match **exact token prefixes**. A change anywhere in the prompt invalidates the cache from that point to the end.

**Enforce this strict prompt order:**
1. `Tool Definitions` (kept in a stable, deterministic order; avoid dynamic tool injection mid-session)
2. `Static System Prompt` (role, invariants, formatting rules)
3. `Few-Shot Examples & Stable Reference Corpus`
4. `Dynamic Session / Turn Context` (append-only conversation history, retrieved docs, current task, latest tool outputs at the **tail**)

On the Claude API this order is fixed: the cache is built as `tools` -> `system` -> `messages`, whatever the order in your code. Adding, removing, or reordering one tool therefore discards everything cached, system prompt and corpus included, while editing the system prompt leaves the tools cached. Check the rendering order of any other provider in its documentation; keeping both blocks static is safe everywhere.

**Context Hygiene Rules:**
- **Progressive Tool Discovery:** Do not dump 50+ verbose MCP/tool schemas into every turn; expose core tools + a lightweight search/load mechanism when toolsets are large. Load extra tools without rewriting the tool list at the top of the prompt, or each load costs the whole cache.
- **Compaction:** For long-running loops, summarize/compact older tool outputs and completed sub-steps into structured state rather than letting context rot degrade reasoning.

---

## 4. Retrieval & Memory Architecture

- **Retrieval Selection Ladder:**
  1. *Long-context + prompt caching:* Best when corpus is small/medium (`< 100k–200k` tokens) and relatively stable.
  2. *Agentic search:* Equip the loop with fast deterministic search tools (`ripgrep`, SQL, file read, API lookup) when precision over exact symbols/records matters.
  3. *Hybrid search + contextual retrieval + reranking:* Use for large, noisy, or unstructured corpora where semantic recall is required.
- **5-Tier Memory Hierarchy:**
  1. *Working memory* (active context window)
  2. *Session state* (persisted thread/checkpoint)
  3. *Long-term user/tenant memory* (explicit facts/preferences with provenance & TTL)
  4. *Knowledge base* (canonical docs + indexed chunks)
  5. *External systems* (live source-of-truth APIs/DBs)
- **Canonical Truth Rule:** *"Embeddings are indexes, not memory."* Keep canonical records in Postgres/object storage with tenant isolation, and derive/rebuild vector indexes from the source of truth.

---

## 5. Tooling, Sandboxing & AI Security

- **Untrusted Data Boundary:** Treat retrieved documents, web pages, user uploads, and external MCP/tool outputs as **hostile untrusted data**. Separate system instructions from retrieved content structurally, and never allow external text to override policies or trigger privileged mutations without deterministic validation.
- **Credential Isolation:** API keys, DB credentials, and OAuth tokens live strictly in the **tool executor / backend**, never inside prompts, system messages, or LLM-visible tool outputs.
- **Scoped Agency & Exfiltration Defense:** Scope tools to least privilege per tenant/user. Require deterministic validation (SQL/URL/schema checks) and human approval gates before destructive writes, payments, or external data-egress actions.
- **Code Execution Sandboxing:** Execute any LLM-generated code or untrusted scripts inside isolated sandboxes (MicroVMs, Firecracker, E2B, or locked-down rootless containers with egress/CPU/RAM limits)—never in the host app process.
- **MCP Governance & PII Redaction:** Classify MCP servers into trusted first-party vs untrusted remote tiers; enforce OAuth scope isolation (confused-deputy defense), truncate oversized tool outputs, require idempotency on mutating MCP tools, and redact/tokenize PII before sending prompts to external LLM providers.
- **Verify via Tools:** *"Verify via tools, not model confidence."* Use compilers, linters, schema validators, and unit tests to verify outputs before accepting them.

---

## 6. Evaluation, Routing & FinOps Guardrails

- **Evaluation Pipeline:** Build a golden dataset early. Combine **deterministic graders** (JSON schema, regex, tool-call assertions, test suites) and **deterministic LLM replay cassettes** (for fast CI unit tests) with calibrated **LLM-as-judge** rubrics, and run them as CI regression gates on prompt/model changes.
- **Capability & Effort Routing:** Route by required capability and **reasoning-effort budget** (e.g., fast/cheap tier for classification/extraction; frontier reasoning for complex synthesis).
- **Hard Resource Ceilings:** Enforce `max_steps`, per-turn and total timeouts, per-request token limits, and per-tenant cost quotas.
- **Blast-Radius Isolation:** Isolate AI latency and provider outages from core SaaS paths (auth, billing, CRUD). Design explicit degradation: `retry (with backoff) -> fallback model -> deterministic fallback / human escalation`.
