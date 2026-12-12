# JSON Schemas

This document defines the JSON schemas used by `skill-creator` across baseline evaluations, validation, security auditing, multi-skill routing, multi-turn evaluations, CI gating, and MCP testing.

---

## Baseline Schemas (Preserved)

### evals.json

Defines the evals for a skill. Located at `evals/evals.json` within the skill directory.

```json
{
  "skill_name": "example-skill",
  "evals": [
    {
      "id": 1,
      "prompt": "User's example prompt",
      "expected_output": "Description of expected result",
      "files": ["evals/files/sample1.pdf"],
      "expectations": [
        "The output includes X",
        "The skill used script Y"
      ]
    }
  ]
}
```

### history.json

Tracks version progression in Improve mode. Located at workspace root.

```json
{
  "started_at": "2026-01-15T10:30:00Z",
  "skill_name": "pdf",
  "current_best": "v2",
  "iterations": [
    {
      "version": "v0",
      "parent": null,
      "expectation_pass_rate": 0.65,
      "grading_result": "baseline",
      "is_current_best": false
    }
  ]
}
```

### grading.json

Output from the grader agent. Located at `<run-dir>/grading.json`.
The viewer depends on the exact field names `text`, `passed`, and `evidence` inside `expectations[]`.

```json
{
  "expectations": [
    {
      "text": "The output includes the name 'John Smith'",
      "passed": true,
      "evidence": "Found in transcript Step 3"
    }
  ],
  "summary": {
    "passed": 1,
    "failed": 0,
    "total": 1,
    "pass_rate": 1.0
  },
  "execution_metrics": {
    "tool_calls": {"Read": 5, "Write": 2, "Bash": 8},
    "total_tool_calls": 15,
    "total_steps": 6,
    "errors_encountered": 0,
    "output_chars": 12450,
    "transcript_chars": 3200
  },
  "timing": {
    "executor_duration_seconds": 165.0,
    "grader_duration_seconds": 26.0,
    "total_duration_seconds": 191.0
  },
  "claims": [],
  "user_notes_summary": {
    "uncertainties": [],
    "needs_review": [],
    "workarounds": []
  },
  "eval_feedback": {
    "suggestions": [],
    "overall": "No suggestions, evals look solid"
  }
}
```

### metrics.json

Output from the executor agent (`<run-dir>/outputs/metrics.json`):
`tool_calls`, `total_tool_calls`, `total_steps`, `files_created`, `errors_encountered`, `output_chars`, `transcript_chars`.

### timing.json

Wall clock timing for a run (`<run-dir>/timing.json`):
`total_tokens`, `duration_ms`, `total_duration_seconds`, and optional `harness`.

### benchmark.json

Output from `scripts/aggregate_benchmark.py`:

```json
{
  "metadata": {
    "skill_name": "pdf",
    "skill_path": "/path/to/pdf",
    "executor_model": "claude-sonnet-4-20250514",
    "analyzer_model": "most-capable-model",
    "timestamp": "2026-01-15T10:30:00Z",
    "evals_run": [1, 2, 3],
    "runs_per_configuration": 3,
    "harnesses": ["claude"]
  },
  "runs": [
    {
      "eval_id": 1,
      "configuration": "with_skill",
      "run_number": 1,
      "result": {
        "pass_rate": 0.85,
        "passed": 6,
        "failed": 1,
        "total": 7,
        "time_seconds": 42.5,
        "tokens": 3800,
        "tool_calls": 18,
        "errors": 0
      },
      "expectations": [{"text": "...", "passed": true, "evidence": "..."}],
      "notes": []
    }
  ],
  "run_summary": {
    "with_skill": {
      "pass_rate": {"mean": 0.85, "stddev": 0.05, "min": 0.80, "max": 0.90},
      "time_seconds": {"mean": 45.0, "stddev": 12.0, "min": 32.0, "max": 58.0},
      "tokens": {"mean": 3800, "stddev": 400, "min": 3200, "max": 4100}
    },
    "without_skill": {
      "pass_rate": {"mean": 0.35, "stddev": 0.08, "min": 0.28, "max": 0.45},
      "time_seconds": {"mean": 32.0, "stddev": 8.0, "min": 24.0, "max": 42.0},
      "tokens": {"mean": 2100, "stddev": 300, "min": 1800, "max": 2500}
    },
    "delta": {
      "pass_rate": "+0.50",
      "time_seconds": "+13.0",
      "tokens": "+1700"
    }
  },
  "notes": []
}
```

### comparison.json & analysis.json

Output from `agents/comparator.md` (`winner`, `reasoning`, `rubric`, `output_quality`, `expectation_results`) and `agents/analyzer.md` (`comparison_summary`, `winner_strengths`, `loser_weaknesses`, `instruction_following`, `improvement_suggestions`, `transcript_insights`).

---

## Extended Schemas (R1–R5)

### validate_skill_detailed (`scripts/quick_validate.py --json`)

```json
{
  "valid": true,
  "mode": "extended",
  "skill_name": "my-skill",
  "skill_path": "/path/to/my-skill",
  "portable": false,
  "runtime_extensions_used": ["context", "hooks"],
  "diagnostics": [
    {
      "code": "EXTENDED_FIELD_IN_STRICT_MODE",
      "severity": "error",
      "field": "context",
      "message": "Field 'context' is a runtime extension not supported in strict agentskills.io mode",
      "portable": false
    }
  ],
  "errors": [],
  "warnings": []
}
```

### security_audit (`scripts/security_audit.py --json`)

```json
{
  "skill_path": "/path/to/skill",
  "passed": false,
  "risk_score": 85,
  "summary": {"critical": 1, "high": 1, "medium": 0, "low": 0, "total": 2},
  "findings": [
    {
      "id": "SEC-INJ-001",
      "category": "prompt_injection",
      "severity": "critical",
      "file": "SKILL.md",
      "line": 14,
      "message": "Indirect prompt injection phrase detected",
      "snippet": "...redacted...",
      "remediation": "Remove instruction-override or jailbreak directives from skill content."
    }
  ]
}
```

### routing_evals.json & Routing Report (`scripts/run_routing_eval.py`)

Input `routing_evals.json`:

```json
{
  "target_skill": "pdf-extractor",
  "cases": [
    {
      "id": "route-1",
      "query": "Extract the tables from quarterly_report.pdf into CSV",
      "expected_skill": "pdf-extractor",
      "acceptable_skills": ["pdf-extractor"],
      "category": "should_win"
    },
    {
      "id": "collide-1",
      "query": "Build an Excel pivot chart from Q4_sales.xlsx",
      "expected_skill": "xlsx-builder",
      "category": "neighbor_skill"
    },
    {
      "id": "none-1",
      "query": "What is the capital of France?",
      "expected_skill": null,
      "category": "no_skill"
    }
  ]
}
```

Output JSON:

```json
{
  "target_skill": "pdf-extractor",
  "harness": "mock",
  "catalog_skills": ["pdf-extractor", "xlsx-builder", "docx-writer"],
  "summary": {
    "total": 6,
    "passed": 6,
    "failed": 0,
    "accuracy": 1.0,
    "target_precision": 1.0,
    "target_recall": 1.0,
    "collision_rate": 0.0
  },
  "confusion_matrix": {"pdf-extractor": {"pdf-extractor": 2}},
  "collisions": [],
  "results": [
    {
      "id": "route-1",
      "query": "...",
      "expected_skill": "pdf-extractor",
      "actual_skills": ["pdf-extractor"],
      "passed": true,
      "collision_type": null
    }
  ]
}
```

### multiturn_evals.json & Multi-Turn Report (`scripts/run_multiturn_eval.py`)

Input `multiturn_evals.json`:

```json
{
  "skill_name": "interactive-wizard",
  "scenarios": [
    {
      "id": "mt-1",
      "name": "clarify-then-generate",
      "turns": [
        {
          "user": "Help me scaffold a config",
          "assertions": [
            {"type": "contains_any", "values": ["environment", "format", "which"]},
            {"type": "tool_not_called", "tool": "Write"}
          ]
        },
        {
          "user": "Use production JSON format",
          "assertions": [
            {"type": "contains", "value": "\"env\": \"production\""},
            {"type": "skill_triggered", "skill": "interactive-wizard"}
          ]
        }
      ]
    }
  ]
}
```

Supported assertion types: `contains`, `not_contains`, `contains_any`, `regex`, `tool_called`, `tool_not_called`, `skill_triggered`, `file_exists`, `json_field_equals`.

Output JSON:

```json
{
  "skill_name": "interactive-wizard",
  "harness": "mock",
  "summary": {
    "total_scenarios": 1,
    "passed_scenarios": 1,
    "failed_scenarios": 0,
    "total_turns": 2,
    "passed_turns": 2,
    "pass_rate": 1.0
  },
  "scenarios": [
    {
      "id": "mt-1",
      "name": "clarify-then-generate",
      "passed": true,
      "turns": [
        {
          "turn_index": 1,
          "user": "...",
          "assistant": "...",
          "tool_calls": [],
          "triggered_skills": [],
          "assertions": [{"text": "...", "passed": true, "evidence": "..."}],
          "passed": true
        }
      ]
    }
  ]
}
```

### CI Gate Report (`scripts/ci_gate.py`)

```json
{
  "passed": false,
  "exit_code": 1,
  "checks": [
    {"name": "validation", "passed": true, "details": "..."},
    {"name": "security_audit", "passed": true, "details": "..."},
    {
      "name": "benchmark_regression",
      "passed": false,
      "baseline": 0.90,
      "candidate": 0.70,
      "delta": -0.20,
      "threshold": -0.05,
      "details": "Pass rate regressed by 0.20 (> max_regression 0.05)"
    }
  ],
  "summary": {"total_checks": 3, "passed": 2, "failed": 1}
}
```

### MCP Test Spec & Report (`scripts/mcp_test_harness.py`)

Input `mcp_test_spec.json`:

```json
{
  "server_name": "mock-db",
  "mock_server": {
    "tools": [
      {
        "name": "query_users",
        "description": "Query users",
        "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer"}}}
      }
    ],
    "responses": {
      "query_users": {"content": [{"type": "text", "text": "[{\"id\": 1}]"}]}
    }
  },
  "scenarios": [
    {
      "id": "mcp-1",
      "prompt": "List the top 5 users",
      "assertions": [
        {"type": "mcp_tool_called", "tool": "query_users"},
        {"type": "mcp_arg_equals", "tool": "query_users", "key": "limit", "value": 5},
        {"type": "contains", "value": "users"}
      ]
    }
  ]
}
```

Output JSON:

```json
{
  "skill_name": "db-helper",
  "server_name": "mock-db",
  "harness": "mock",
  "protocol_check": {"passed": true, "tools_exposed": ["query_users"]},
  "static_contract_check": {
    "passed": true,
    "referenced_tools": ["query_users"],
    "missing_tools": [],
    "excessive_wildcards": []
  },
  "scenarios": [
    {
      "id": "mcp-1",
      "passed": true,
      "tool_calls": [{"tool": "query_users", "arguments": {"limit": 5}}],
      "assertions": [{"text": "...", "passed": true, "evidence": "..."}]
    }
  ],
  "summary": {"total": 1, "passed": 1, "failed": 0}
}
```
