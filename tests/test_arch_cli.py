"""Self-check for system-architect's CLI. Run: python3 tests/test_arch_cli.py"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

CLI_PATH = Path(__file__).resolve().parent.parent / "skills" / "system-architect" / "scripts" / "arch_cli.py"
SPEC = importlib.util.spec_from_file_location("arch_cli", CLI_PATH)
assert SPEC is not None and SPEC.loader is not None
arch_cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(arch_cli)


def write_files(root: Path, files: dict[str, object]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            content if isinstance(content, str) else json.dumps(content, indent=2),
            encoding="utf-8",
        )


class TestArchCli(unittest.TestCase):
    def test_scan_nextjs_prisma_openai(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_files(
                root,
                {
                    "package.json": {
                        "name": "saas-ai-app",
                        "description": "upgrade tool",  # must not match 'pg'
                        "dependencies": {
                            "next": "15.0.0",
                            "react": "19.0.0",
                            "@prisma/client": "6.0.0",
                            "openai": "4.0.0",
                            "better-auth": "1.0.0",
                        },
                        "devDependencies": {"prisma": "6.0.0"},
                    },
                    "src/app/page.tsx": "export default function Page() { return null; }\n",
                },
            )
            res = arch_cli.cmd_scan(root)
            self.assertEqual(res["recommended_domain"], "both")
            self.assertIn("next", res["frontend"])
            self.assertIn("@prisma/client", res["database"])
            self.assertNotIn("pg", res["database"])
            self.assertIn("openai", res["ai_sdks"])
            self.assertIn("better-auth", res["auth"])

    def test_scan_python_fastapi_sqlalchemy_anthropic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_files(
                root,
                {
                    "pyproject.toml": (
                        '[project]\nname = "ai-api"\n'
                        'dependencies = ["fastapi>=0.115", "sqlalchemy>=2.0", "anthropic>=0.40"]\n'
                    ),
                    "app/main.py": "from fastapi import FastAPI\n",
                },
            )
            res = arch_cli.cmd_scan(root)
            self.assertEqual(res["recommended_domain"], "both")
            self.assertIn("fastapi", res["backend"])
            self.assertIn("sqlalchemy", res["database"])
            self.assertIn("anthropic", res["ai_sdks"])

    def test_adr_new_and_adr_check_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            created = arch_cli.cmd_adr_new(root, "Use Modular Monolith")
            self.assertEqual(created["adr_id"], "0001")
            adr_file = Path(created["file"])
            index_file = Path(created["index_file"])
            self.assertTrue(adr_file.is_file())
            self.assertTrue(index_file.is_file())
            self.assertIn("0001-use-modular-monolith.md", index_file.read_text(encoding="utf-8"))

            # Freshly scaffolded ADR has placeholders -> adr_check should fail
            bad_check = arch_cli.cmd_adr_check(root)
            self.assertFalse(bad_check["valid"])

            # Fill ADR cleanly with all required sections and 8 facets
            adr_file.write_text(
                "# ADR-0001: Use Modular Monolith\n\n"
                "- **Status:** accepted\n\n"
                "## Context\n3-person SaaS team.\n\n"
                "## Options Considered\n- Option A: Modular monolith\n- Option B: 2 services\n- Option C: Microservices\n\n"
                "## Trade-off Analysis\n"
                "- Why: Fast iteration\n"
                "- Advantages: Low ops\n"
                "- Disadvantages: Shared deploy\n"
                "- Hidden complexity: Module coupling\n"
                "- Operational burden: Minimal\n"
                "- Scaling limits: ~100k users vertical\n"
                "- Migration / Exit strategy: Extract at >=4/7\n"
                "- Alternatives: Option B/C\n\n"
                "## Decision\nChoose Option A.\n\n"
                "## Guardrails & Fitness Checks\nRun boundary-check in CI.\n\n"
                "## Revisit Trigger\nRevisit when >=4/7 split criteria hold.\n",
                encoding="utf-8",
            )
            good_check = arch_cli.cmd_adr_check(root)
            self.assertTrue(good_check["valid"], good_check)

    def test_boundary_check_detects_domain_leak_cycle_and_size(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            big_body = "\n".join(f"export const x{i} = {i};" for i in range(1005))
            write_files(
                root,
                {
                    "src/domain/billing.ts": "import { PrismaClient } from '@prisma/client';\nexport const b = 1;\n",
                    "src/app/a.ts": "import { b } from './b';\nexport const a = b;\n",
                    "src/app/b.ts": "import { a } from './a';\nexport const b = a;\n",
                    "src/app/god.ts": big_body + "\n",
                },
            )
            res = arch_cli.cmd_boundary_check(root, max_lines=500, critical_lines=1000)
            self.assertEqual(res["overall_status"], "FAIL")
            ids = {f["check_id"] for f in res["findings"]}
            self.assertEqual(ids, {"A2", "A3", "A7"})

    def test_boundary_check_clean_repo_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_files(
                root,
                {
                    "src/domain/invoice.py": "from dataclasses import dataclass\n@dataclass\nclass Invoice:\n    id: str\n",
                    "src/infra/pg_repo.py": "from ..domain.invoice import Invoice\n",
                },
            )
            res = arch_cli.cmd_boundary_check(root)
            self.assertEqual(res["overall_status"], "PASS")
            self.assertEqual(res["findings"], [])

    def test_boundary_check_relative_next_and_comments_and_multiline_and_a4(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_files(
                root,
                {
                    "src/domain/next.ts": "export const step = 1;\n",
                    "src/domain/workflow.ts": (
                        "import { step } from './next';\n"
                        "// import { PrismaClient } from '@prisma/client';\n"
                        "/* import { Express } from 'express'; */\n"
                        "export const w = step;\n"
                    ),
                    "src/domain/bad_multiline.ts": (
                        "import {\n"
                        "  PrismaClient\n"
                        "} from '@prisma/client';\n"
                        "export const p = PrismaClient;\n"
                    ),
                    "src/application/use_case.ts": "import { ctrl } from '../interfaces/http';\nexport const u = ctrl;\n",
                    "src/interfaces/http.ts": "export const ctrl = 1;\n",
                    "src/shared/helper.ts": "export const h = 1;\n",
                    "src/billing/use_helper.ts": "import { h } from '../shared/helper';\nexport const bh = h;\n",
                },
            )
            res = arch_cli.cmd_boundary_check(root)
            self.assertEqual(res["overall_status"], "FAIL")
            a3_files = {(f["file"], f["line"]) for f in res["findings"] if f["check_id"] == "A3"}
            self.assertNotIn(("src/domain/workflow.ts", 1), a3_files)
            self.assertNotIn(("src/domain/workflow.ts", 2), a3_files)
            self.assertIn(("src/domain/bad_multiline.ts", 1), a3_files)
            self.assertIn(("src/application/use_case.ts", 1), a3_files)
            a4_files = {f["file"] for f in res["findings"] if f["check_id"] == "A4"}
            self.assertIn("src/shared/helper.ts", a4_files)

    def test_adr_check_rejects_empty_table_and_unedited_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            created = arch_cli.cmd_adr_new(root, "Empty Facets")
            adr_file = Path(created["file"])
            adr_file.write_text(
                "# ADR-0001: Empty Facets\n\n"
                "- **Status:** proposed\n"
                "- **Tier:** mvp | growth | scale\n\n"
                "## Context\nValid context.\n\n"
                "## Options Considered\nA, B, C.\n\n"
                "## Trade-off Analysis\n"
                "| Facet | Option A | Option B |\n|---|---|---|\n"
                "| **Why** | | |\n"
                "| **Advantages** | Fast | Slow |\n"
                "| **Disadvantages** | None | Ops |\n"
                "| **Hidden complexity** | Low | High |\n"
                "| **Operational burden** | Low | High |\n"
                "| **Scaling limits** | 100k | 1M |\n"
                "| **Migration / Exit strategy** | Easy | Hard |\n"
                "| **Alternatives** | B | A |\n\n"
                "## Decision\n[Chosen option and justification.]\n\n"
                "## Guardrails\nCI checks.\n\n"
                "## Revisit Trigger\n100k users.\n",
                encoding="utf-8",
            )
            res = arch_cli.cmd_adr_check(root)
            self.assertFalse(res["valid"])
            msgs = " ".join(e["message"] for e in res["errors"])
            self.assertIn("mvp | growth | scale", msgs)
            self.assertIn("Empty trade-off table cells", msgs)
            self.assertIn("[Chosen ", msgs)

    def test_scan_detects_ci_tsconfig_reviews_and_blueprint_review_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_files(
                root,
                {
                    "tsconfig.json": '{"compilerOptions": {"baseUrl": "."}}',
                    ".github/workflows/ci.yml": "name: ci\n",
                    "docs/architecture/reviews/2026-12-14-api.md": (
                        "# Review\n- **Verdict:** **NO-GO**\n\n"
                        "## 1. Reviewer Lens Summaries\n- Skeptic: O1\n\n"
                        "## 2. Prioritized Findings\n| Severity | Check ID | Location | Issue | Fix |\n|---|---|---|---|---|\n| BLOCKER | O1 | app.ts:1 | Liveness | Decouple |\n\n"
                        "## 4. Verification Commands Run\n- boundary-check\n"
                    ),
                    "docs/architecture/blueprints/mvp.md": (
                        "# Blueprint\n\n- **Tier:** mvp\n\n"
                        "## 1. System Context\nB2B SaaS\n\n"
                        "## 2. Topology & Component Boundaries\nModular monolith\n\n"
                        "## 3. Capability-First API Contracts\nPOST /projects\n\n"
                        "## 4. Data Ownership\nPostgres RLS\n\n"
                        "## 9. Build Guardrails & Walking Skeleton\nSlice 1\n"
                    ),
                },
            )
            scan = arch_cli.cmd_scan(root)
            self.assertTrue(scan["tsconfig"])
            self.assertEqual(scan["ci_workflows"], ["ci.yml"])
            self.assertEqual(scan["existing_reviews"], ["2026-12-14-api.md"])
            self.assertTrue(arch_cli.cmd_blueprint_check(root / "docs/architecture/blueprints/mvp.md")["valid"])
            self.assertTrue(arch_cli.cmd_review_check(root / "docs/architecture/reviews/2026-12-14-api.md")["valid"])


def run_boundary(files: dict[str, object]) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        write_files(Path(tmp), files)
        return arch_cli.cmd_boundary_check(Path(tmp))


def check_ids(res: dict) -> list[str]:
    return sorted(f["check_id"] for f in res["findings"])


class TestBoundaryMissedProblems(unittest.TestCase):
    ALIAS_CYCLE = {
        "src/a/one.ts": 'import { two } from "@/b/two";\nexport const one = two;\n',
        "src/b/two.ts": 'import { one } from "@/a/one";\nexport const two = one;\n',
    }

    def test_alias_cycle_found_with_real_world_tsconfigs(self) -> None:
        paths = '"compilerOptions": {"paths": {"@/*": ["./src/*"]}}'
        for name, tsconfig in {
            "glob include (Next.js default)": "{" + paths + ', "include": ["next-env.d.ts", "**/*.ts", "**/*.tsx"]}',
            "$schema url": '{"$schema": "https://json.schemastore.org/tsconfig", ' + paths + "}",
            "trailing commas": '{"compilerOptions": {"paths": {"@/*": ["./src/*",],},},}',
            "comments": "{\n// don't break\n/* block */ " + paths + "}",
        }.items():
            with self.subTest(name):
                self.assertEqual(check_ids(run_boundary({**self.ALIAS_CYCLE, "tsconfig.json": tsconfig})), ["A2"])

    def test_cycle_between_dotted_filenames(self) -> None:
        res = run_boundary(
            {
                "src/user.service.ts": 'import { O } from "./order.service";\nexport class U {}\n',
                "src/order.service.ts": 'import { U } from "./user.service";\nexport class O {}\n',
            }
        )
        self.assertEqual(check_ids(res), ["A2"])

    def test_js_extension_still_resolves_to_ts_source(self) -> None:
        res = run_boundary(
            {
                "src/a.ts": 'import { b } from "./b.js";\nexport const a = b;\n',
                "src/b.ts": 'import { a } from "./a.js";\nexport const b = a;\n',
            }
        )
        self.assertEqual(check_ids(res), ["A2"])

    def test_domain_cannot_import_infrastructure_packages(self) -> None:
        for spec in (
            "stripe", "knex", "mysql2/promise", "@nestjs/common", "ai", "@supabase/supabase-js", "@aws-sdk/client-s3", "axios",
        ):
            with self.subTest(js=spec):
                res = run_boundary({"src/domain/a.ts": f'import x from "{spec}";\nexport const a = x;\n'})
                self.assertEqual(check_ids(res), ["A3"])
        for mod in ("psycopg", "psycopg2", "asyncpg", "flask", "sqlmodel", "stripe", "langchain", "pydantic_ai", "httpx"):
            with self.subTest(py=mod):
                self.assertEqual(check_ids(run_boundary({"app/domain/a.py": f"import {mod}\n"})), ["A3"])

    def test_domain_may_import_pure_libraries(self) -> None:
        res = run_boundary(
            {
                "src/domain/a.ts": 'import { z } from "zod";\nexport const a = z;\n',
                "app/domain/b.py": "import decimal\nfrom pydantic import BaseModel\n",
            }
        )
        self.assertEqual(res["findings"], [])

    def test_import_following_another_statement_is_not_swallowed(self) -> None:
        side_effect = run_boundary(
            {"src/domain/a.ts": 'import "@prisma/client";\nimport { z } from "zod";\nexport const a = z;\n'}
        )
        self.assertEqual([(f["check_id"], f["line"]) for f in side_effect["findings"]], [("A3", 1)])
        after_export = run_boundary(
            {
                "src/domain/a.ts": 'export const V = 1\nconst db = require("pg")\nexport { h } from "./h"\n',
                "src/domain/h.ts": "export const h = 1\n",
            }
        )
        self.assertEqual([(f["check_id"], f["line"]) for f in after_export["findings"]], [("A3", 2)])

    def test_python_from_package_import_submodule(self) -> None:
        cycle = run_boundary(
            {"pkg/__init__.py": "", "pkg/a.py": "from pkg import b\n", "pkg/b.py": "from . import a\n"}
        )
        self.assertEqual(check_ids(cycle), ["A2"])
        leak = run_boundary(
            {"app/__init__.py": "", "app/infra/__init__.py": "", "app/domain/a.py": "from app import infra\n"}
        )
        self.assertEqual(check_ids(leak), ["A3"])

    def test_nothing_analyzed_is_never_a_pass(self) -> None:
        res = run_boundary({"domain/order.go": 'package domain\nimport "gorm.io/gorm"\n'})
        self.assertEqual(res["overall_status"], "NOT_ANALYZED")
        self.assertEqual(res["not_analyzed"], {".go": 1})
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(arch_cli.main(["boundary-check", "--target", tmp]), 2)
            with self.assertRaises(NotADirectoryError):
                arch_cli.cmd_boundary_check(Path(tmp) / "missing")

    def test_partly_analyzed_repo_lists_the_skipped_languages(self) -> None:
        res = run_boundary({"web/a.ts": "export const a = 1;\n", "api/main.go": "package main\n"})
        self.assertEqual(res["overall_status"], "PASS")
        self.assertEqual(res["not_analyzed"], {".go": 1})


class TestBoundaryFalseBlockers(unittest.TestCase):
    def test_type_only_cycles_are_allowed(self) -> None:
        for name, a_import in {
            "import type": 'import type { B } from "./b";',
            "inline type": 'import { type B, type C } from "./b";',
            "export type": 'export type { B } from "./b";',
        }.items():
            with self.subTest(name):
                res = run_boundary(
                    {
                        "src/a.ts": a_import + "\nexport const a = 1;\n",
                        "src/b.ts": 'import { a } from "./a";\nexport type B = typeof a;\nexport type C = B;\n',
                    }
                )
                self.assertEqual(res["findings"], [])
        py = run_boundary(
            {
                "pkg/__init__.py": "",
                "pkg/a.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from pkg.b import B\nx = 1\n",
                "pkg/b.py": "from pkg.a import x\n",
            }
        )
        self.assertEqual(py["findings"], [])

    def test_mixed_type_and_value_import_is_still_a_cycle(self) -> None:
        res = run_boundary(
            {
                "src/a.ts": 'import { type B, b } from "./b";\nexport const a = b;\n',
                "src/b.ts": 'import { a } from "./a";\nexport const b = a;\nexport type B = 1;\n',
            }
        )
        self.assertEqual(check_ids(res), ["A2"])

    def test_type_import_of_infrastructure_in_domain_is_still_a_leak(self) -> None:
        res = run_boundary({"src/domain/a.ts": 'import type { User } from "@prisma/client";\nexport type A = User;\n'})
        self.assertEqual(check_ids(res), ["A3"])

    def test_generated_files_have_no_size_limit(self) -> None:
        big = "\n".join(f"export const x{i} = {i};" for i in range(1005)) + "\n"
        for rel, body in {
            "src/api.d.ts": big,
            "src/generated/client.ts": big,
            "src/routes.gen.ts": big,
            "src/schema.ts": "/* eslint-disable */\n// This file is auto-generated. Do not edit.\n" + big,
        }.items():
            with self.subTest(rel):
                self.assertEqual(run_boundary({rel: body})["findings"], [])
        self.assertEqual(check_ids(run_boundary({"src/hand_written.ts": big})), ["A7"])

    def test_domain_inside_a_package_named_ui(self) -> None:
        ok = {"packages/ui/src/domain/a.ts": 'import { b } from "./b";\nexport const a = b;\n',
              "packages/ui/src/domain/b.ts": "export const b = 1;\n"}
        self.assertEqual(run_boundary(ok)["findings"], [])
        leak = {"packages/ui/src/domain/a.ts": 'import { b } from "../infra/b";\nexport const a = b;\n',
                "packages/ui/src/infra/b.ts": "export const b = 1;\n"}
        self.assertEqual(check_ids(run_boundary(leak)), ["A3"])

    def test_changed_since_only_counts_problems_touched_by_the_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def git(*args: str) -> None:
                subprocess.run(
                    ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                    check=True, capture_output=True,
                )

            write_files(root, {"src/domain/old.ts": 'import x from "pg";\nexport const o = x;\n', "src/ok.ts": "export const k = 1;\n"})
            git("init", "-b", "main")
            git("add", ".")
            git("commit", "-m", "base")
            git("checkout", "-b", "feature")
            write_files(root, {"src/ok.ts": "export const k = 2;\n"})
            git("commit", "-am", "change")

            self.assertEqual(arch_cli.cmd_boundary_check(root)["overall_status"], "FAIL")
            res = arch_cli.cmd_boundary_check(root, changed_since="main")
            self.assertEqual(res["overall_status"], "PASS")
            self.assertEqual(res["findings"], [])
            self.assertEqual([f["file"] for f in res["findings_outside_change"]], ["src/domain/old.ts"])

            # An uncommitted new file belongs to the change too.
            write_files(root, {"src/domain/new.ts": 'import x from "pg";\nexport const n = x;\n'})
            res = arch_cli.cmd_boundary_check(root, changed_since="main")
            self.assertEqual([f["file"] for f in res["findings"]], ["src/domain/new.ts"])
            self.assertEqual(res["overall_status"], "FAIL")

            with self.assertRaises(ValueError):
                arch_cli.cmd_boundary_check(root, changed_since="no-such-ref")

    def test_skill_scripts_respect_their_own_size_limit(self) -> None:
        res = arch_cli.cmd_boundary_check(CLI_PATH.parent)
        self.assertEqual([f for f in res["findings"] if f["severity"] == "BLOCKER"], [])


ASSETS = CLI_PATH.parent.parent / "assets"

FILLED_ADR = """# ADR-0001: Keep billing in the monolith

- **Status:** accepted
- **Tier:** mvp
- **Door Type:** One-Way
- **Explanation Level:** medium

## Context
Three engineers, one deploy.

## Decision Drivers
- Team size

## Options Considered
- Option A, B and C

## Trade-off Analysis

| Facet | Option A | Option B | Option C |
|---|---|---|---|
| **Why** | a | b | c |
| **Advantages** | a | b | c |
| **Disadvantages** | a | b | c |
| **Hidden complexity** | a | b | c |
| **Operational burden** | a | b | c |
| **Scaling limits** | a | b | c |
| **Migration / Exit strategy** | a | b | c |
| **Alternatives** | a | b | c |

## Decision
Option A, gate score 0/7.

## Guardrails & Fitness Checks
- boundary-check in CI

## Revisit Trigger
- 4/7 reached
"""

FILLED_REVIEW = """# Architecture Guardrail Review: Orders

- **Tier:** growth
- **Verdict:** **CONDITIONAL-GO**

## 1. Reviewer Lens Summaries
- Skeptic: O4

## 2. Prioritized Findings

| Severity | Check ID | Location / Quote | Issue | Required Fix |
|---|---|---|---|---|
| HIGH | `O4` | api.ts:3 | No cost cap | Add a cap |

## 4. Verification Commands Run
- boundary-check: PASS
"""

FILLED_BLUEPRINT = """# Architecture Blueprint: Tracker

- **Tier:** growth
- **Domain:** saas

## 1. System Context & Constraints `[MVP+]`
B2B tracker.

## 2. Topology & Component Boundaries `[MVP+]`
Modular monolith.

## 3. Capability-First API Contracts `[MVP+]`
POST /projects

## 4. Data Ownership & Consistency Matrix `[MVP+]`
Postgres with RLS.

## 6. Failure Modes & Degradation Table `[GROWTH+]`

| Dependency | Failure Mode | Recovery |
|---|---|---|
| Stripe | Timeout | Outbox retry |

## 7. Eight-Question Operational Readiness Gate `[GROWTH+]`

| Question | Answer |
|---|---|
| 1. Monitored | p95 latency |

## 9. Build Guardrails & Walking Skeleton `[MVP+]`
First slice: create a project.
"""


class TestDocumentValidators(unittest.TestCase):
    def adr_messages(self, text: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            created = arch_cli.cmd_adr_new(Path(tmp), "Billing")
            Path(created["file"]).write_text(text, encoding="utf-8")
            return " / ".join(e["message"] for e in arch_cli.cmd_adr_check(Path(tmp))["errors"])

    def errors(self, check, text: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            path.write_text(text, encoding="utf-8")
            res = check(path)
            self.assertEqual(res["valid"], not res["errors"])
            return " / ".join(res["errors"])

    def test_filled_documents_are_valid(self) -> None:
        self.assertEqual(self.adr_messages(FILLED_ADR), "")
        self.assertEqual(self.errors(arch_cli.cmd_review_check, FILLED_REVIEW), "")
        self.assertEqual(self.errors(arch_cli.cmd_blueprint_check, FILLED_BLUEPRINT), "")

    def test_unfilled_templates_are_rejected(self) -> None:
        for check, name in (
            (arch_cli.cmd_review_check, "review-report-template.md"),
            (arch_cli.cmd_blueprint_check, "blueprint-template.md"),
        ):
            with self.subTest(name):
                self.assertIn("Unresolved placeholder", self.errors(check, (ASSETS / name).read_text(encoding="utf-8")))

    def test_one_leftover_template_placeholder_is_rejected(self) -> None:
        review = FILLED_REVIEW.replace("- Skeptic: O4", "- Skeptic: [2–3 line summary]")
        self.assertIn("[2–3 line summary]", self.errors(arch_cli.cmd_review_check, review))
        blueprint = FILLED_BLUEPRINT.replace("B2B tracker.", "- **Hard Constraints:** [Compliance, residency, budget, team size]")
        self.assertIn("[Compliance, residency", self.errors(arch_cli.cmd_blueprint_check, blueprint))

    def test_review_verdict_must_match_the_findings(self) -> None:
        go = FILLED_REVIEW.replace("**CONDITIONAL-GO**", "**GO**")
        self.assertIn("HIGH", self.errors(arch_cli.cmd_review_check, go))
        self.assertEqual(self.errors(arch_cli.cmd_review_check, go.replace("| HIGH |", "| HIGH (resolved) |")), "")
        blocker = FILLED_REVIEW.replace("| HIGH |", "| **BLOCKER** |")
        self.assertIn("NO-GO", self.errors(arch_cli.cmd_review_check, blocker))

    def test_adr_needs_a_decision_and_not_only_drivers(self) -> None:
        decision = "## Decision\nOption A, gate score 0/7.\n\n"
        self.assertIn("Missing required section: Decision", self.adr_messages(FILLED_ADR.replace(decision, "")))
        self.assertIn("Empty required section: Decision", self.adr_messages(FILLED_ADR.replace(decision, "## Decision\n\n")))

    def test_adr_facets(self) -> None:
        no_advantages = FILLED_ADR.replace("| **Advantages** | a | b | c |\n", "")
        self.assertIn("Trade-off Analysis: advantages", self.adr_messages(no_advantages))
        only_a = FILLED_ADR.replace("| a | b | c |", "| a | | |")
        self.assertIn("Empty trade-off table cells for facet: why", self.adr_messages(only_a))

    def test_blueprint_sections_follow_the_tier(self) -> None:
        check = arch_cli.cmd_blueprint_check
        start, end = FILLED_BLUEPRINT.index("## 6."), FILLED_BLUEPRINT.index("## 9.")
        short = FILLED_BLUEPRINT[:start] + FILLED_BLUEPRINT[end:]
        growth = self.errors(check, short)
        self.assertIn("Failure Modes", growth)
        self.assertIn("Operational Readiness", growth)
        self.assertEqual(self.errors(check, short.replace("**Tier:** growth", "**Tier:** mvp")), "")
        self.assertIn("Rollout", self.errors(check, FILLED_BLUEPRINT.replace("**Tier:** growth", "**Tier:** scale")))
        self.assertIn("Control Loop", self.errors(check, FILLED_BLUEPRINT.replace("**Domain:** saas", "**Domain:** both")))
        self.assertIn("Tier", self.errors(check, FILLED_BLUEPRINT.replace("- **Tier:** growth\n", "")))

    def test_blueprint_rejects_unanswered_table_rows(self) -> None:
        unanswered = FILLED_BLUEPRINT.replace("| 1. Monitored | p95 latency |", "| 1. Monitored | |")
        self.assertIn("1. Monitored", self.errors(arch_cli.cmd_blueprint_check, unanswered))


class TestAdrIndex(unittest.TestCase):
    def test_backslash_in_title_does_not_break_the_index(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for title in ("First", r"Match ids with \d+ in C:\data", "Third"):
                created = arch_cli.cmd_adr_new(root, title)
            index = Path(created["index_file"]).read_text(encoding="utf-8")
            self.assertIn(r"Match ids with \d+ in C:\data", index)
            self.assertEqual(index.count("| 000"), 3)

    def test_index_links_work_in_a_custom_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_files(root, {"docs/index.md": "# Documentation home\n"})
            created = arch_cli.cmd_adr_new(root, "Use Postgres", adr_rel_dir="docs/adr")
            index = Path(created["index_file"])
            link = re.search(r"\]\(([^)]+)\)", index.read_text(encoding="utf-8")).group(1)
            self.assertTrue((index.parent / link).is_file(), link)
            # docs/index.md is often the home page of a documentation site.
            self.assertEqual((root / "docs/index.md").read_text(encoding="utf-8"), "# Documentation home\n")
            messages = [e["message"] for e in arch_cli.cmd_adr_check(root, "docs/adr")["errors"]]
            self.assertFalse([m for m in messages if "index" in m], messages)


class TestScanCoverage(unittest.TestCase):
    def scan(self, files: dict[str, object]) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            write_files(Path(tmp), files)
            return arch_cli.cmd_scan(Path(tmp))

    def test_finds_decisions_outside_the_default_folder(self) -> None:
        for folder in ("docs/architecture/ADRs", "docs/adr", "docs/decisions", "doc/adr"):
            with self.subTest(folder):
                res = self.scan({f"{folder}/0001-use-postgres.md": "# ADR", f"{folder}/README.md": "# About"})
                self.assertEqual((res["adr_dir"], res["existing_adrs"]), (folder, ["0001-use-postgres.md"]))
        self.assertIsNone(self.scan({"README.md": "x"})["adr_dir"])

    def test_reads_pnpm_workspaces(self) -> None:
        yaml = "catalog:\n  react: 19\npackages:\n  # apps\n  - 'apps/*'\n  - \"packages/my-lib\"\n  - '!**/test/**'\nonlyBuiltDependencies:\n  - esbuild\n"
        self.assertEqual(self.scan({"pnpm-workspace.yaml": yaml})["monorepo_workspaces"], ["apps/*", "packages/my-lib"])

    def test_detects_java_stacks(self) -> None:
        pom = (
            "<project><artifactId>shop</artifactId><modules><module>billing</module></modules><dependencies>"
            "<dependency><artifactId>spring-boot-starter-web</artifactId></dependency>"
            "<dependency><artifactId>postgresql</artifactId></dependency></dependencies></project>"
        )
        maven = self.scan({"pom.xml": pom})
        self.assertEqual(maven["backend"], ["spring-boot-starter-web"])
        self.assertEqual(maven["database"], ["postgresql"])
        self.assertEqual(maven["monorepo_workspaces"], ["billing"])
        gradle = self.scan(
            {"build.gradle.kts": 'dependencies {\n  implementation("org.springframework.boot:spring-boot-starter-webflux")\n  implementation("dev.langchain4j:langchain4j:1.0.0")\n}\n'}
        )
        self.assertEqual(gradle["backend"], ["spring-boot-starter-webflux"])
        self.assertEqual(gradle["recommended_domain"], "both")

    def test_unknown_stack_recommends_no_domain(self) -> None:
        self.assertIsNone(self.scan({"README.md": "x"})["recommended_domain"])


class TestReviewerCoverage(unittest.TestCase):
    """Every Check ID must be assigned to a reviewer, or nobody looks for it."""

    def test_every_check_id_has_a_reviewer(self) -> None:
        skill = CLI_PATH.parent.parent
        guide = (skill / "references/review-and-guardrails.md").read_text(encoding="utf-8")
        defined = set(re.findall(r"(?m)^- \*\*`([A-Z]+\d)`", guide))
        self.assertGreater(len(defined), 30)
        for rel in ("SKILL.md", "references/review-and-guardrails.md", "assets/review-report-template.md"):
            text = (skill / rel).read_text(encoding="utf-8")
            lenses = "\n".join(re.findall(r"(?m)^.*\*\*(?:Failure & Ops Skeptic|Boundary & Security Adversary|Simplicity & Deletion Advocate).*$", text))
            assigned = set()
            for prefix, first, last in re.findall(r"\b([A-Z]+)(\d)(?:–[A-Z]+(\d))?", lenses):
                assigned |= {f"{prefix}{n}" for n in range(int(first), int(last or first) + 1)}
            with self.subTest(rel):
                self.assertEqual(defined - assigned, set())


class TestWritesStayInsideTheRepo(unittest.TestCase):
    """A cloned repo may ship symlinks that point at files such as ~/.bashrc."""

    def assert_refused(self, prepare, adr_rel_dir: str = "docs/architecture/ADRs") -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo, outside = Path(tmp) / "repo", Path(tmp) / "outside"
            repo.mkdir()
            write_files(outside, {"victim.txt": "original"})
            prepare(repo, outside)
            with self.assertRaises(ValueError):
                arch_cli.cmd_adr_new(repo, "Test", adr_rel_dir=adr_rel_dir)
            self.assertEqual([p.name for p in outside.rglob("*")], ["victim.txt"])
            self.assertEqual((outside / "victim.txt").read_text(encoding="utf-8"), "original")
            self.assertEqual(list(repo.rglob("0001-*.md")), [])

    def test_index_symlink_is_refused(self) -> None:
        def prepare(repo: Path, outside: Path) -> None:
            (repo / "docs/architecture").mkdir(parents=True)
            (repo / "docs/architecture/index.md").symlink_to(outside / "victim.txt")

        self.assert_refused(prepare)

    def test_symlinked_folder_is_refused(self) -> None:
        self.assert_refused(lambda repo, outside: (repo / "docs").symlink_to(outside))

    def test_folder_outside_the_target_is_refused(self) -> None:
        self.assert_refused(lambda repo, outside: None, adr_rel_dir="../outside")


if __name__ == "__main__":
    unittest.main(verbosity=2)
