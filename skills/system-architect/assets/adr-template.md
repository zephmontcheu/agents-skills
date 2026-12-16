# ADR-{{ID}}: {{TITLE}}

- **Status:** {{STATUS}}
- **Date:** {{DATE}}
- **Tier:** mvp | growth | scale
- **Door Type:** One-Way | Two-Way
- **Explanation Level:** beginner | medium | expert

<!-- If Explanation Level is beginner, add a "## Plain-English Summary & Key Terms" block here. Omit in medium/expert. -->

## Context

[State the concrete problem, existing codebase constraints, and scale/latency/compliance requirements. Tag inferred constraints `[ASSUMED]`.]

## Decision Drivers

- [Driver 1: e.g., team size / deploy independence / consistency requirement]
- [Driver 2: e.g., latency or cost ceiling at 10x load]

## Options Considered

- **Option A (Simplest / Default):** [Describe minimal-parts option]
- **Option B (Balanced / Incremental):** [Describe balanced option]
- **Option C (Specialized / Ambitious):** [Describe specialized or distributed option]

## Trade-off Analysis

| Facet | Option A | Option B | Option C |
|---|---|---|---|
| **Why** | | | |
| **Advantages** | | | |
| **Disadvantages** | | | |
| **Hidden complexity** | | | |
| **Operational burden** | | | |
| **Scaling limits** | | | |
| **Migration / Exit strategy** | | | |
| **Alternatives** | | | |

## Decision

[State the chosen option and the exact falsifiable criteria that justify it (e.g., microservice gate score X/7, or why staying in the modular monolith wins).]

## Guardrails & Fitness Checks

- [Boundary / invariant to enforce in code or CI, e.g., `arch_cli.py boundary-check`, Outbox dedup table, tenant isolation check]

## Revisit Trigger

- [Concrete measurable threshold that triggers re-evaluating this decision, e.g., p95 > 400ms at 10k active tenants or > 4/7 service split criteria met]
