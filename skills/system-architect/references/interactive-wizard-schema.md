# Interactive Browser Wizard Schema (`--interactive` / `--interactif`)

Contract between the `system-architect` agent and `scripts/interactive_wizard.py`.
The interactive wizard is an **educational architecture studio**: every section and option must explain the underlying mechanism, concrete trade-offs, code/SQL/pipeline examples, and vector architectural schematics (`diagram_spec`) at or above the depth of non-interactive mode.

## 1. Input: `session.json`

```json
{
  "title": "Acme SaaS + AI Architecture",
  "subtitle": "Architectural decision studio",
  "mode": "blueprint",
  "tier": "growth",
  "domain": "both",
  "level": "medium",
  "repo_summary": {
    "frontend": ["next"],
    "database": ["@prisma/client"],
    "ai_sdks": ["openai"]
  },
  "sections": [
    {
      "id": "topology",
      "title": "Topology & Module Boundaries",
      "badge": "One-Way Door",
      "why_it_matters": "Splitting services too early multiplies deployment, tracing, and consistency overhead.",
      "mental_model": "Modular monoliths keep domain boundaries strict in-process while deferring network hops until >= 4/7 microservice criteria hold.",
      "diagram": "interfaces/ -> application/ -> domain/ <- infrastructure/",
      "diagram_spec": {
        "kind": "flow",
        "caption": "Inward dependency rule: domain defines ports; infrastructure implements them.",
        "groups": [
          {"id": "g1", "label": "Single Deployable Process", "x": 16, "y": 16, "w": 500, "h": 228, "tone": "neutral"}
        ],
        "nodes": [
          {"id": "ui", "label": "Interfaces", "sublabel": "HTTP / Workers", "x": 36, "y": 96, "w": 120, "h": 64, "tone": "neutral"},
          {"id": "app", "label": "Application", "sublabel": "Use cases", "x": 196, "y": 96, "w": 120, "h": 64, "tone": "accent"},
          {"id": "dom", "label": "Domain", "sublabel": "Entities & Ports", "x": 356, "y": 96, "w": 136, "h": 64, "tone": "positive"},
          {"id": "pg", "label": "PostgreSQL", "sublabel": "ACID + RLS", "x": 556, "y": 96, "w": 140, "h": 64, "tone": "accent"}
        ],
        "edges": [
          {"from": "ui", "to": "app", "label": "calls"},
          {"from": "app", "to": "dom", "label": "invokes"},
          {"from": "dom", "to": "pg", "label": "via adapter", "dashed": true}
        ],
        "callouts": [
          {"label": "0/7 split gate", "detail": "No cross-service network hops or distributed sagas.", "tone": "positive"}
        ]
      },
      "depends_on": null,
      "questions": [
        {
          "id": "topology_choice",
          "prompt": "Which service topology should we adopt?",
          "type": "single",
          "default": "modular_monolith",
          "allow_custom": true,
          "depends_on": null,
          "options": [
            {
              "value": "modular_monolith",
              "label": "Option A: Modular Monolith",
              "recommended": true,
              "summary": "Single deployable unit with strict domain boundaries and a shared PostgreSQL database.",
              "deep_explanation": "All business modules run in one process, communicating via explicit application ports and in-process calls. One CI/CD pipeline, one migration stream, and local ACID transactions.",
              "when_to_choose": ["Team size 1-15 engineers", "< 4/7 microservice extraction criteria met"],
              "when_to_avoid": ["Regulatory physical isolation required", "Team > 20 blocked on deploy coupling"],
              "concrete_example": "src/modules/billing/domain/ports.ts <- src/modules/billing/infra/stripe_repo.ts",
              "cost_profile": "1x: 1 app instance + 1 managed DB (~$30/mo) -> 10x: vertical + read replica (~$250/mo)",
              "why": "Fastest iteration with zero distributed-systems tax.",
              "advantages": ["Zero network hops", "ACID transactions", "Fastest iteration"],
              "disadvantages": ["Single scaling unit", "Requires boundary discipline"],
              "hidden_complexity": "Unenforced imports can silently couple modules.",
              "ops_burden": "Low — one CI/CD pipeline and one observability stack.",
              "scaling_limit": "~100k+ MAU with vertical scaling + read replicas.",
              "exit_strategy": "Extract a module only when >= 4/7 microservice criteria hold.",
              "alternatives": "Option B (Monolith + Workflow Engine) or Option C (Microservices).",
              "gate_note": "0/7 Microservice Extraction Gate",
              "diagram_spec": null
            }
          ]
        }
      ]
    }
  ]
}
```

### Field Reference
- **Top-level `level`:** `"beginner" | "medium" | "expert"` (default `"medium"`). Persisted in `decisions.json` when the user toggles the live switcher.
- **Section fields:** `id`, `title`, `badge` (`"One-Way Door"`, `"Two-Way Door"`, `"BLOCKER"`, `"HIGH"`, `"MVP+"`, `"GROWTH+"`), `why_it_matters`, `mental_model`, `beginner_intro` (plain-language analogy), `what_breaks_if_skipped` (concrete failure scenario), `glossary` (`list[{"term": str, "definition": str}]`), optional `diagram` / `diagram_spec`, `depends_on`, `questions`.
- **Option educational fields:** `explanations` (`{"beginner": str, "medium": str, "expert": str}`), `deep_explanation` (fallback), `when_to_choose` (`list[str]`), `when_to_avoid` (`list[str]`), `concrete_example` (`str`), `cost_profile` (`str`), plus the 8 trade-off facets (`why`, `advantages`/`pros`, `disadvantages`/`cons`, `hidden_complexity`, `ops_burden`, `scaling_limit`, `exit_strategy`, `alternatives`, `gate_note`).
- **`diagram_spec` (`kind: "flow" | "kv_cache"`):**
  - `"flow"`: `caption`, `groups` (`id, label, x, y, w, h, tone`), `nodes` (`id, label, sublabel, x, y, w, h, tone`), `edges` (`from, to, label, dashed, tone`), `callouts` (`label, detail, tone`) on a `720 x 260` viewBox.
  - `"kv_cache"`: `caption`, `segments` (`label, sublabel, weight, cached, tone`), `callouts`.
  - Valid `tone` values: `"neutral"`, `"accent"`, `"positive"`, `"caution"`, `"danger"`.

## 2. Output: `decisions.json`

Written by `interactive_wizard.py` at startup and on every draft save (`status: "in_progress"`), then finalized on **Finalize & Send to Agent** (`status: "completed"`).

- **`answer_sources`** (`{question_id: source}`) says how much weight each entry of `answers` carries:
  - `"chosen"`: the user picked or typed it.
  - `"default_kept"`: the user saw the preselected answer, or clicked **Apply defaults**, and left it.
  - `"default_unseen"`: preselected, and the user never opened that section. Treat it as `[ASSUMED]`.
- **`session_id`**: an interrupted session resumes only when the same session (title, mode, tier, domain, and sections) is launched again. Any other existing file is renamed to `decisions.<timestamp>.bak.json` and the wizard starts empty.
