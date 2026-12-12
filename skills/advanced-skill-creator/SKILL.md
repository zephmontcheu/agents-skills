---
name: advanced-skill-creator
description: Create new skills, modify and improve existing skills, validate agentskills.io portability and security, and run multi-harness, multi-skill routing, multi-turn, MCP, and CI benchmark evaluations. Use when users want to build a skill from scratch, audit or harden an existing skill, compare skill performance, or optimize a skill's triggering description.
license: Apache-2.0
compatibility: Requires Python 3.10+ and uv for reproducible script execution.
---

# Skill Creator

Create, validate, harden, evaluate, and package production-ready agent skills.

At a high level, the skill lifecycle follows these stages:
- Decide **architecture** first (Skill vs Hook vs MCP vs Subagent) and capture intent
- Draft `SKILL.md` with least-privilege permissions and portable or runtime-extended primitives
- Validate schema/portability (`scripts/quick_validate.py`) and run a security audit (`scripts/security_audit.py`)
- Run test cases (with-skill vs baseline, multi-skill routing, multi-turn, or MCP mock tests) across available harnesses
- Present outputs to the user via `eval-viewer/generate_review.py` alongside `benchmark.json`
- Iterate based on user feedback and quantitative signals, optimize description triggering, enforce `scripts/ci_gate.py`, and package `.skill`

Pay attention to the user's familiarity with engineering terminology—explain terms like "JSON", "assertion", or "harness" briefly if the user seems non-technical.

---

## Stage 1: Capture Intent, Architecture & Draft

### 1. Capture Intent & Choose the Right Primitive

Extract what you can from the conversation history first (tools used, sequence of steps, corrections, output formats), then clarify gaps:
1. What should this skill enable the agent to do, and when should it trigger?
2. What are the expected inputs/outputs and verifiable success criteria?
3. Should it be **strictly portable** (`agentskills.io`) or use **runtime extensions** (`context: fork`, `hooks`, `paths`)?
4. **Architecture check**: Before defaulting to a Skill, consult `references/architecture-decision-matrix.md` to confirm whether part of the workflow belongs in a **Hook** (deterministic safety/formatting), **MCP Server** (stateful/credentialed external APIs), or **Subagent** (isolated high-volume context).

### 2. Anatomy & Progressive Disclosure

```text
skill-name/
├── SKILL.md (required: YAML frontmatter + Markdown instructions, <500 lines)
└── Bundled Resources (optional)
    ├── scripts/    - Reproducible Python/CLI scripts (PEP 723 + `uv run`)
    ├── references/ - Domain docs loaded on demand (add TOC if >300 lines)
    └── assets/     - Templates, icons, HTML viewers, output fixtures
```

Three-level loading keeps context lean:
1. **Metadata** (`name` + `description`, ~100 words) — always in context; put all "when to trigger" guidance in `description` (slightly proactive to prevent undertriggering).
2. **`SKILL.md` body** (<500 lines ideal) — loaded when triggered; explain *why* instructions matter instead of brittle all-caps mandates.
3. **Bundled resources** — loaded or executed only when needed.

### 3. Frontmatter Primitives & Portability (`agentskills.io` vs Extended)

Consult `references/agentskills-portability.md` for full field schemas and migration rules:
- **Portable (`agentskills.io`)**: `name` (kebab-case matching directory name), `description` (no `<`/`>`), `license`, `compatibility`, `metadata`, `allowed-tools` (space-delimited string in strict mode).
- **Runtime-extended**: `context: fork`, `agent`, `background`, `paths` (globs), `disable-model-invocation` (set `true` on deploy/delete/publish skills), `user-invocable`, `hooks` (`PreToolUse`/`PostToolUse`/`Stop`), `model`, `effort`, `argument-hint`, and live `` !`command` `` context injection.
- **Least-privilege `allowed-tools`**: Scope permissions narrowly (e.g., `Read Grep Bash(git *)`) rather than bare `Bash`, `*`, or `mcp__*`.
- **Reproducible scripts**: Put PEP 723 metadata (`# /// script`) in bundled Python scripts so they run cleanly via `uv run`.

### 4. Validate & Security Audit Early

Run both checks after drafting and before distributing:

```bash
uv run scripts/quick_validate.py <skill-dir> --mode extended --json
uv run scripts/quick_validate.py <skill-dir> --strict-portable --json   # for agentskills.io portability
uv run scripts/security_audit.py <skill-dir> --json
```

Read `references/security-guidelines.md` for indirect prompt injection defense, secret redaction, hook safety, and least-privilege patterns.

---

## Stage 2: Running & Evaluating Test Cases

Save prompts to `evals/evals.json` (see `references/schemas.md`), and place run artifacts in a sibling `<skill-name>-workspace/iteration-<N>/` directory.

### Core With-Skill vs Baseline Loop

1. **Spawn runs in parallel** (with-skill AND baseline in the same turn), organizing outputs into `eval-<ID>/<config>/run-<N>/outputs/` (e.g., `run-1/`; flat `<config>/outputs/` is also supported by the aggregator):
   - New skill: baseline is `without_skill/` (no skill).
   - Improving an existing skill: snapshot first (`cp -r <skill-path> <workspace>/skill-snapshot/`), then run baseline into `old_skill/`.
   - Write `eval_metadata.json` (`eval_id`, `eval_name`, `prompt`, `assertions`) per `eval-<ID>/` directory.
2. **Draft assertions while runs execute**: Focus on objectively verifiable outcomes (`evals/evals.json`). Subjective design/writing skills rely primarily on human review.
3. **Capture `timing.json` immediately** when each subagent finishes (`total_tokens`, `duration_ms`, `total_duration_seconds`).
4. **Grade, aggregate, and analyze**:
   - Grade each run into `grading.json` using `agents/grader.md` (exact expectation keys: `text`, `passed`, `evidence`).
   - Aggregate benchmark stats:
     ```bash
     uv run scripts/aggregate_benchmark.py <workspace>/iteration-N --skill-name <name>
     ```
   - Perform an analyst pass using `agents/analyzer.md` to surface non-discriminating assertions, high-variance evals, or cross-harness tradeoffs.
   - Optional blind A/B comparison: use `agents/comparator.md` and `agents/analyzer.md`.
5. **Launch the Eval Viewer before revising**:
   ```bash
   uv run eval-viewer/generate_review.py <workspace>/iteration-N \
     --skill-name "<name>" \
     --benchmark <workspace>/iteration-N/benchmark.json
   ```
   Pass `--previous-workspace <workspace>/iteration-<N-1>` on iteration 2+, or `--static <path>.html` in headless/no-browser environments.
6. **Read `feedback.json` and generalize improvements**: Focus on feedback complaints, keep the prompt lean, explain the *why*, and bundle repeated helper logic into `scripts/`.

---

## Stage 3: Realistic Evals, Cross-Harness, MCP & CI

Beyond single-skill runs, validate production readiness across harnesses and realistic conditions:

### Agnostic Trigger Evaluation & Description Optimization (`--harness`)

Generate 20 realistic trigger queries (8–10 should-trigger, 8–10 tricky near-miss should-not-trigger), review with the user via `assets/eval_review.html`, and run the agnostic optimizer (`--harness claude|agy|mock`):

```bash
uv run scripts/run_eval.py --eval-set <evals.json> --skill-path <skill-dir> --harnesses claude,agy
uv run scripts/run_loop.py --eval-set <evals.json> --skill-path <skill-dir> --harness claude --max-iterations 5 --verbose
```

Use `scripts/generate_report.py` to render an HTML report of optimization iterations, then apply `best_description` (selected on held-out test score).

### Multi-Skill Routing & Collision Eval

Test whether the target skill wins without stealing queries from neighboring skills:

```bash
uv run scripts/run_routing_eval.py \
  --eval-set <routing_evals.json> \
  --skill-path <skill-dir> \
  --catalog <catalog-dir-or-json> \
  --harness mock
```

### Multi-Turn / Interactive Eval

Verify clarification-before-mutation, stateful follow-ups, and turn assertions inside isolated per-scenario temp workspaces:

```bash
uv run scripts/run_multiturn_eval.py \
  --scenarios <multiturn_evals.json> \
  --skill-path <skill-dir> \
  --harness mock
```

### MCP-Dependent Skill Testing

Read `references/mcp-testing-strategy.md` and test contract alignment, JSON-RPC 2.0 stdio mock behavior, and error recovery:

```bash
uv run scripts/mcp_test_harness.py \
  --skill-path <skill-dir> \
  --spec <mcp_test_spec.json> \
  --harness mock --json
```

### CI Non-Regression Gate

Enforce validation, security, benchmark pass-rate/token regressions, routing accuracy, and multi-turn rates in CI (exits non-zero on failure):

```bash
uv run scripts/ci_gate.py \
  --skill-path <skill-dir> \
  --mode extended \
  --benchmark <candidate-benchmark.json> \
  --baseline-benchmark <baseline-benchmark.json> \
  --fail-on-security high
```

---

## Stage 4: Packaging & Environment Adaptations

Package a validated, audited `.skill` archive (respecting `.skillignore` and excluding `tests/`, `fixtures/`, `evals/`, `*-workspace`, and hidden files):

```bash
uv run scripts/package_skill.py <path/to/skill-folder> [output-dir] --mode extended --security-audit
```

### Environment Adaptations
- **Updating an existing installed skill**: Preserve its exact `name` and directory name; copy read-only skills to a writable temp directory before editing and packaging.
- **Headless / remote / no-subagent sessions**: Use `--static <path>.html` with `eval-viewer/generate_review.py` (or present outputs inline when no browser is available), run test cases sequentially if subagents are unavailable, and use `--harness mock` when external CLIs are absent or unauthenticated.

---

## Reference Index

- `agents/grader.md` — Expectation grading, claims verification, multi-turn & MCP notes
- `agents/comparator.md` — Blind A/B output comparison rubric
- `agents/analyzer.md` — Post-hoc comparison analysis & benchmark pattern notes
- `references/schemas.md` — All JSON input/output schemas
- `references/agentskills-portability.md` — `agentskills.io` strict vs extended primitives & migration
- `references/architecture-decision-matrix.md` — Skill vs Hook vs MCP vs Subagent decision guide
- `references/mcp-testing-strategy.md` — 3-tier MCP testing & mock JSON-RPC 2.0 strategy
- `references/security-guidelines.md` — Prompt injection, secret hygiene & least-privilege guide
