---
name: system-architect
description: >-
  Make comparative software architecture decisions and write Architecture
  Decision Records (ADRs) comparing monolith vs microservices, data stores,
  queues vs durable workflows, and RAG vs agentic search vs single-loop agents;
  design system blueprints; and enforce build guardrails for Web/SaaS
  full-stack applications and AI/agent systems, including an optional
  step-by-step interactive browser wizard (--interactive). Use when evaluating
  architectural trade-offs, designing a system/domain/API/data/AI blueprint
  before building, or running an adversarial architecture and boundary review on
  a proposal, PR, or codebase. Defer repo AI-onboarding (AGENTS.md/CLAUDE.md
  setup), line-level code style reviews, low-level SQL query tuning, and
  vulnerability patching to dedicated skills.
license: MIT
compatibility: Requires Python 3.10+ (standard library only) or uv to run bundled helper scripts.
metadata:
  version: "1.0.0"
  category: "architecture"
  domains: "web-saas-fullstack, ai-agents"
---

# system-architect

Make proportional, evidence-grounded architecture decisions, write concrete blueprints, and enforce build guardrails for **Web/SaaS full-stack** applications and **AI / agent systems**.

Good architecture matches reversibility and scale: an MVP needs a 1-page brief, 1–2 key ADRs, and a walking skeleton—not 12 waterfall documents or a microservice monorepo. Irreversible one-way doors get multi-option trade-off analysis and isolated adversarial critique.

## Modes, Tiers & Domains

Flags may be passed explicitly (e.g., `--mode blueprint --tier mvp --domain both`) or inferred from context:

| Flag | Values | Purpose |
|---|---|---|
| `--mode` | `decide` \| `blueprint` \| `guard` | `decide`: evaluate options & write an ADR; `blueprint`: design system, contracts & build guardrails; `guard`: run adversarial & boundary review on a proposal, PR, or codebase |
| `--tier` | `mvp` \| `growth` \| `scale` | `mvp`: 1-page brief + 1–2 key ADRs + vertical slice; `growth`: full blueprint + API/data/failure matrices + 8-question ops gate; `scale`: adds tenancy/isolation deep dive, 10x cost/capacity curves, rollout/rollback & migration plan |
| `--domain` | `saas` \| `ai` \| `both` | `saas`: Web/SaaS full-stack; `ai`: AI apps & agents; `both`: SaaS product with AI/agent capabilities |
| `--level` | `beginner` \| `medium` \| `expert` | Explanation depth (default: `medium`). Shorthands: `--beginner` (`--debutant`), `--medium` (`--intermediaire`), `--expert`. |
| `--interactive` | flag (alias `--interactif`) | Launch a step-by-step local browser wizard presenting each architecture section with Option A/B/C trade-offs, saving progressive choices to `decisions.json` before generating final artifacts |

## Explanation Depth Levels (`--beginner`, `--medium`, `--expert`)

Architectural rigor, security invariants, and build guardrails stay **identical** across all levels—never weaken boundaries or skip checks for beginners. Only pedagogical framing and density change:
- **`beginner` (`--beginner`, `--debutant`):** Explain every choice with plain-English analogies, concrete *"What breaks if skipped"* failure stories, and inline term definitions; prepend a `## Plain-English Summary & Key Terms` block at the top of generated ADRs/blueprints/reviews.
- **`medium` (`--medium`, `--intermediaire`, default):** Balanced engineering depth—clear mental models, concrete examples, and 8-facet trade-offs without textbook clutter. Default silently to `medium` when omitted.
- **`expert` (`--expert`):** Terse Staff/Principal density—lead with failure modes, edge cases, numeric scale inflections, and exact invariants; omit introductory prose.

## Bundled CLI (`scripts/arch_cli.py` & `scripts/interactive_wizard.py`)

`<skill-dir>` is the directory containing this `SKILL.md`. Both scripts use Python 3.10+ standard library only (`python3` or `uv run`):

```bash
python3 <skill-dir>/scripts/arch_cli.py scan --target . --json
python3 <skill-dir>/scripts/arch_cli.py adr-new --target . --title "Modular monolith over microservices"
python3 <skill-dir>/scripts/arch_cli.py adr-check --target . --json
python3 <skill-dir>/scripts/arch_cli.py boundary-check --target . --json   # for a PR, add: --changed-since origin/main
python3 <skill-dir>/scripts/arch_cli.py blueprint-check --file docs/architecture/blueprints/<slug>.md --json
python3 <skill-dir>/scripts/arch_cli.py review-check --file docs/architecture/reviews/<date>-<slug>.md --json
python3 <skill-dir>/scripts/interactive_wizard.py --session .architecture-wizard/session.json --output .architecture-wizard/decisions.json
```

## Workflow

### Step 1 — Ground in the Existing Codebase (Brownfield First)

Whenever working inside a repository, run `arch_cli.py scan --target . --json` first. Read detected manifests and any existing ADRs (the scan reports their folder as `adr_dir`) or `docs/architecture/` blueprints so recommendations respect existing stack choices, module boundaries, and migration costs instead of assuming a greenfield rewrite.

- If `adr_dir` is not `docs/architecture/ADRs`, keep the project's own folder: pass `--dir <adr_dir>` to `adr-new` and `adr-check`. `adr-check` then also reads the older ADRs, which may follow another format; fix only the errors on ADRs you wrote.
- If `recommended_domain` is `null`, the stack was not recognised: infer the domain from the request or ask.

### Step 2 — Sequential Clarification Gate

Before writing an ADR, blueprint, or review, identify missing high-leverage constraints (typically 2–4 max):
- Target tier (`mvp` / `growth` / `scale`) and growth/scale horizon.
- Hard constraints: compliance/residency, latency/availability targets, budget, or team size.
- One-way-door boundaries (tenancy model, auth/identity boundary, data store, public API contract).
- For AI features: whether deterministic logic or a single structured call can replace an agent loop.

Ask **one question at a time**, presenting a `(Recommended)` default grounded in the repo scan. In an interactive conversation where the user can reply, do **not** run `adr-new`, `Write`, or `write_to_file` until missing constraints are clarified—ask your single focused question first with a `(Recommended)` default and wait for the answer. Only apply the non-interactive `[ASSUMED]` fallback when the prompt explicitly tells you to proceed with defaults or when no user follow-up turn is possible.

#### Interactive Browser Mode (`--interactive` / `--interactif`)

When `--interactive` (or `--interactif`) is passed, replace chat-based questioning with the step-by-step browser wizard:
1. Run `arch_cli.py scan --target . --json` (if in a repository) and read `references/interactive-wizard-schema.md` plus the matching domain references.
2. Author a tailored `.architecture-wizard/session.json` as an **educational architecture studio** (matching or exceeding the depth of non-interactive mode): populate `level`, `mental_model`, `beginner_intro`, `what_breaks_if_skipped`, `glossary`, `explanations.{beginner,medium,expert}`, `when_to_choose`, `when_to_avoid`, `concrete_example`, `cost_profile`, all 8 trade-off facets, and declarative `diagram_spec` vector SVG schematics (`flow` or `kv_cache`) for every major option (or use `--preset blueprint|decide|guard` with `--beginner|--medium|--expert`).
3. Run `python3 <skill-dir>/scripts/interactive_wizard.py --session .architecture-wizard/session.json --output .architecture-wizard/decisions.json` **as a background command** (in Claude Code, `run_in_background: true`). It opens the browser with a live `Beginner | Medium | Expert` switcher and stays running until the user clicks **Finalize** (up to 30 minutes), so a foreground call would be cut off by the shell timeout. Give the user the full URL it prints (it contains an access token valid for this run only), then wait for the command to exit. In headless environments, pass `--static <file.html>` instead.
4. When the command exits, read `.architecture-wizard/decisions.json` and continue only if `status` is `"completed"`; otherwise tell the user the session was not finished (running the same command again resumes it). Check `answer_sources` before relying on an answer: `chosen` and `default_kept` are the user's decisions, while `default_unseen` is a preselected answer nobody looked at, so tag it `[ASSUMED]`. Then generate the final Blueprint, ADRs (`adr-new` + `adr-check`), or Guardrail Report at the `level` recorded in `decisions.json` from these choices—do not re-ask already answered questions in chat, except a `default_unseen` one-way door, which deserves one question.

### Step 3 — Load Matching Reference Guides

Load only the references needed for the active mode and domain:
- **Always:** `references/decision-rubrics.md` (tier matrix, one-way vs two-way doors, 4/7 microservice gate, 8 trade-off facets, myths table).
- **If `--domain saas` or `both`:** `references/fullstack-saas-patterns.md` (default stack, capability APIs, request pipeline order, expand-contract migrations, caching, outbox/workflows, liveness/readiness, auth/ReBAC/SSRF).
- **If `--domain ai` or `both`:** `references/ai-agent-architecture.md` (control-loop ladder, prefix-stable KV prompt caching, retrieval ladder, credential isolation, sandboxing, evals & FinOps).
- **If `--mode guard` or any one-way-door decision:** `references/review-and-guardrails.md` (anchored Check IDs `A1–A8`, `D1–D8`, `S1–S6`, `AI1–AI6`, `O1–O6`, isolated reviewer lenses, fitness functions, verdict rubric).

### Step 4 — Execute Mode & Write File-Backed Artifacts

#### Mode `decide`
1. Classify the decision as **Two-Way Door** (reversible locally) or **One-Way Door** (costly to reverse).
2. For One-Way Doors, apply the **Anti-Anchoring Rule**: never approve the first idea. Compare **Option A** (simplest/default), **Option B** (balanced/incremental), and **Option C** (ambitious/specialized) across all **8 mandatory trade-off facets**: `Why`, `Advantages`, `Disadvantages`, `Hidden complexity`, `Operational burden`, `Scaling limits`, `Migration / Exit strategy`, and `Alternatives`.
3. Scaffold the ADR with `arch_cli.py adr-new --target . --title "<title>"` (which uses `assets/adr-template.md` and updates the ADR index), fill every section with concrete evidence, and validate with `arch_cli.py adr-check --target . --json`.

#### Mode `blueprint`
Write a tier-matched blueprint to `docs/architecture/blueprints/<slug>.md` (or user-specified path) using `assets/blueprint-template.md`:
- Keep only sections matching the selected `--tier` (`[MVP+]`, `[GROWTH+]`, `[SCALE]`).
- Enforce **Capability-First APIs**, **Data Ownership & Consistency**, **AI Control Loop & Cost Bounds** (when AI is in scope), **Failure Modes & Degradation**, and the **8-Question Operational Readiness Gate**.
- Include **Build Guardrails**: inward dependency rule (`UI / HTTP / Workers -> Application -> Domain <- Infrastructure`), module public entrypoints, `>= 2` consumers before extracting to `shared/`, and stack-matched fitness-function config (`dependency-cruiser`, `eslint-plugin-boundaries`, `import-linter`, or `arch_cli.py boundary-check`).
- End with a **Walking Skeleton / Vertical Slice** plan that exercises the riskiest integration end-to-end first.
- Run `arch_cli.py blueprint-check --file <blueprint> --json` and fix every error it reports (it checks the sections required by the tier and leftover template text).

#### Mode `guard`
1. If reviewing a repository, run `arch_cli.py boundary-check --target . --json` and inspect relevant diffs/files directly. For a PR or diff, add `--changed-since <base-ref>`: only problems in changed files count toward the verdict, and `findings_outside_change` is existing debt to mention separately. The tool reads JS/TS and Python only: when the status is `NOT_ANALYZED` or `not_analyzed` lists other languages, review those boundaries by hand and say so instead of reporting a pass.
2. Run **3 isolated adversarial reviewers** against the target + active Check IDs from `references/review-and-guardrails.md` (use parallel subagents when available; otherwise execute 3 sequential unrevised passes and explicitly note in the report that passes were not context-isolated):
   - **Failure & Ops Skeptic:** `O1–O6`, `AI5–AI6`, `D5–D8`
   - **Boundary & Security Adversary:** `A1–A8`, `D1–D4`, `S1–S6`, `AI3–AI4`
   - **Simplicity & Deletion Advocate:** `A1`, `A4`, `AI1–AI2`, and the myths table in `references/decision-rubrics.md`
3. Merge findings ordered `BLOCKER -> HIGH -> CHOICE`, citing exact **Check ID** and **`file:line` or quoted section**. Drop unbacked taste opinions or claims contradicting the myths table and list dropped items explicitly.
4. Write the report to `docs/architecture/reviews/<YYYY-MM-DD>-<slug>.md` using `assets/review-report-template.md` with a rubric-backed verdict (**GO** / **CONDITIONAL-GO** / **NO-GO**)—never an unanchored 0–10 score. Then run `arch_cli.py review-check --file <report> --json` and fix every error it reports.

### Step 5 — Verify & Summarize

Run the checker for each artifact created or edited (`adr-check`, `blueprint-check`, `review-check`) until it reports `valid: true`. Confirm every cited file path or command exists (mark uncreated targets `[PROPOSED]`). Reply concisely with:
- Decision or Verdict (`GO` / `CONDITIONAL-GO` / `NO-GO`)
- Any `[ASSUMED]` constraints
- Top guardrails / blockers and required fixes
- Paths of written artifacts

## Non-Negotiable Rules

- Never invent repository files, dependencies, metrics, or benchmark numbers.
- Never self-grade a design without running the 3 adversarial lenses in `guard` mode.
- Prefer deleting unnecessary components over adding abstractions, queues, or services.
