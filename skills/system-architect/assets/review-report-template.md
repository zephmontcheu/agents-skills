# Architecture Guardrail Review: {{TITLE}}

- **Date:** {{DATE}}
- **Target:** [Proposal / PR / Repository path]
- **Tier:** mvp | growth | scale
- **Explanation Level:** beginner | medium | expert
- **Isolation Mode:** isolated-subagents | sequential-fallback (not context-isolated)
- **Verdict:** **GO** | **CONDITIONAL-GO** | **NO-GO**

## 1. Reviewer Lens Summaries

- **Failure & Ops Skeptic (`O1–O6`, `AI5–AI6`, `D5–D8`):** [2–3 line summary]
- **Boundary & Security Adversary (`A1–A8`, `D1–D4`, `S1–S6`, `AI3–AI4`):** [2–3 line summary]
- **Simplicity & Deletion Advocate (`A1`, `A4`, `AI1–AI2`, Myths):** [2–3 line summary]

## 2. Prioritized Findings

| Severity | Check ID | Location / Quote | Issue | Required Fix | Owner |
|---|---|---|---|---|---|
| BLOCKER | | | | | |
| HIGH | | | | | |
| CHOICE | | | | | |

## 3. Dropped Taste Opinions / Myth Rejections

- [Any reviewer point dropped because it lacked Check-ID evidence or contradicted `references/decision-rubrics.md` Myths]

## 4. Verification Commands Run

- `arch_cli.py boundary-check --target . --json` -> [summary, languages not analyzed, or N/A]
- `arch_cli.py adr-check --target . --json` -> [summary or N/A]
