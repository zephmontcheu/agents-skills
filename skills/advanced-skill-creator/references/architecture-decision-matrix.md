# Architecture Decision Matrix: Skill vs Hook vs MCP vs Subagent

Choosing the right primitive prevents brittle prompt hacks, context bloat, and security gaps. Use this matrix during skill design (`Capture Intent` and `Interview`) before writing `SKILL.md`.

---

## 1. Comparison Matrix

| Dimension | **Skill (`SKILL.md`)** | **Hook (`PreToolUse`/`PostToolUse`/`Stop`)** | **MCP Server** | **Subagent (`context: fork` / `agents/*.md`)** |
|---|---|---|---|---|
| **Primary Purpose** | Reusable procedural workflows, domain expertise, templates | Deterministic guardrails, validation, formatting, policy gates | External stateful APIs, databases, OAuth/credentialed tools | Isolated exploration, parallel runs, blind grading |
| **Triggering** | Model-selected via `description` (or user `/slash`, `paths`) | Automatic on runtime lifecycle events | Tool calls exposed to model via JSON-RPC schema | Delegated explicitly or via `context: fork` |
| **Determinism** | Probabilistic (LLM follows Markdown guidance) | **Deterministic** (shell/HTTP/script exit code blocks or allows) | **Deterministic** protocol & typed input/output schema | Isolated LLM execution (can run scripts/tools inside) |
| **Context Window** | Shares caller context (progressive disclosure keeps it lean) | Zero prompt tokens unless emitting feedback | Tool schemas stay in context; heavy data stays external | **Separate context window** (returns concise summary) |
| **External State / Auth** | Stateless (local bundled scripts only) | Local process / policy check | Stateful connections, secrets/OAuth isolated from prompt | Inherits or scopes tools for task duration |
| **Portability** | High (`agentskills.io` standard) | Runtime-specific (`hooks` in extended mode) | High (MCP open standard across clients) | Medium (`context: fork` is runtime-extended) |
| **Security Boundary** | Prompt instructions are advisory, NOT a security boundary | **Hard enforcement boundary** (`PreToolUse` can block calls) | **Credential boundary** (server holds API keys/DB creds) | **Blast-radius isolation** via restricted `allowed-tools` |

---

## 2. When to Choose Each Primitive

### Choose a **Skill** when:
- You are teaching the agent *how* to perform a multi-step workflow (code review conventions, report formatting, domain checklists).
- Output quality improves with examples, templates (`assets/`), or domain docs (`references/`).
- You want cross-agent portability under `agentskills.io`.

### Choose a **Hook** when:
- A rule **must never be violated** (blocking `rm -rf`, enforcing lint/typecheck before `Stop`, preventing edits to protected files).
- You need automatic post-edit formatting (`PostToolUse` running `ruff` or `prettier`).
- **Anti-pattern**: Relying on "NEVER run X" in `SKILL.md` prose for a security invariant. Use a `PreToolUse` hook instead.

### Choose an **MCP Server** when:
- The task requires authenticated external APIs, live database queries, ticketing systems, or stateful resources.
- Credentials should live inside the server process rather than being exposed to the model or `SKILL.md`.
- **Anti-pattern**: Embedding API keys or `curl` wrappers with credentials inside `SKILL.md` or `scripts/`.

### Choose a **Subagent** (`context: fork` or `agents/*.md`) when:
- Investigation reads dozens of files or long logs that would pollute the main conversation context.
- You need parallel independent execution (e.g., running `with_skill` vs `without_skill` evals or blind A/B comparison).
- **Anti-pattern**: Using `context: fork` for tiny, 1-step formatting tasks where spawning a subagent adds unnecessary latency.

---

## 3. Recommended Hybrid Patterns

1. **Skill + Hook (Safe Deploy / Code Hygiene)**:
   - Skill provides deployment checklist and rollback steps (`disable-model-invocation: true`).
   - `PreToolUse` hook verifies clean git status and blocks unapproved targets deterministically.
2. **Skill + MCP Server (Database / SaaS Workflow)**:
   - MCP Server exposes typed read/write tools (`query_db`, `get_schema`) and manages credentials.
   - Skill teaches query safety, schema-first inspection, and `allowed-tools` scoping (`mcp__db__get_schema mcp__db__query_db`).
3. **Skill + Subagent (Deep Audit / Research)**:
   - Skill sets `context: fork` and `agent: Explore` with read-only `allowed-tools: Read Grep Glob` so large codebase scans return only distilled findings to the main session.
