#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Deterministic architecture helper CLI for system-architect.

Subcommands:
  scan             Detect stack, workspaces, CI, fitness configs, and architecture docs.
  adr-new          Scaffold the next numbered ADR and update index.md.
  adr-check        Validate ADRs for sections, 8 non-empty facets, metadata, and index sync.
  boundary-check   Check file sizes, cycles, inward boundaries, and shared/ fan-in.
  blueprint-check  Validate a blueprint markdown file for required sections and placeholders.
  review-check     Validate a guardrail review report for verdict, lenses, and BLOCKER consistency.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also works when loaded by file path

from boundary_check import cmd_boundary_check  # noqa: E402
from repo_scan import checked_path, cmd_scan  # noqa: E402

REQUIRED_ADR_HEADINGS = [
    ("Context", r"\bcontext\b"),
    ("Options Considered", r"options considered"),
    ("Trade-off Analysis", r"trade-?off analysis"),
    ("Decision", r"\bdecision\b(?! (drivers|context))"),
    ("Guardrails", r"guardrails"),
    ("Revisit Trigger", r"revisit trigger"),
]

REQUIRED_FACETS = [
    ("why", "why"),
    ("advantages", "advantages"),
    ("disadvantages", "disadvantages"),
    ("hidden complexity", "hidden complexity"),
    ("operational burden", "operational burden"),
    ("scaling limits", "scaling limits"),
    ("migration/exit strategy", "migration|exit"),
    ("alternatives", "alternatives"),
]

# (label, heading pattern, tiers that need it, domains that need it)
ALL_TIERS = ("mvp", "growth", "scale")
ALL_DOMAINS = ("saas", "ai", "both")
REQUIRED_BLUEPRINT_HEADINGS = [
    ("System Context", r"system context", ALL_TIERS, ALL_DOMAINS),
    ("Topology & Boundaries", r"topology|boundaries", ALL_TIERS, ALL_DOMAINS),
    ("API Contracts", r"\bapi\b", ALL_TIERS, ALL_DOMAINS),
    ("Data Ownership", r"\bdata\b", ALL_TIERS, ALL_DOMAINS),
    ("AI / Agent Control Loop", r"control loop", ALL_TIERS, ("ai", "both")),
    ("Failure Modes & Degradation", r"failure", ("growth", "scale"), ALL_DOMAINS),
    ("Operational Readiness Gate", r"readiness", ("growth", "scale"), ALL_DOMAINS),
    ("Scale & Rollout Plan", r"rollout", ("scale",), ALL_DOMAINS),
    ("Build Guardrails & Walking Skeleton", r"guardrails|walking skeleton", ALL_TIERS, ALL_DOMAINS),
]

REQUIRED_REVIEW_HEADINGS = [
    ("Reviewer Lens Summaries", r"reviewer lens|summaries"),
    ("Prioritized Findings", r"findings"),
    ("Verification Commands", r"verification"),
]

FALLBACK_ADR_TEMPLATE = """# ADR-{{ID}}: {{TITLE}}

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

[Chosen option and justification.]

## Guardrails & Fitness Checks

- [Boundary / invariant to enforce in code or CI]

## Revisit Trigger

- [Concrete measurable threshold that triggers re-evaluating this decision]
"""

INDEX_START = "<!-- ADR_INDEX_START -->"

INDEX_END = "<!-- ADR_INDEX_END -->"


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or "decision"


def _load_adr_template() -> str:
    tpl_path = Path(__file__).resolve().parent.parent / "assets" / "adr-template.md"
    if tpl_path.is_file():
        return tpl_path.read_text(encoding="utf-8")
    return FALLBACK_ADR_TEMPLATE


def _index_path(adr_dir: Path) -> Path:
    # Next to our own ADRs/ folder; inside any other one, since docs/index.md may be a site's home page.
    return (adr_dir.parent if adr_dir.name == "ADRs" else adr_dir) / "index.md"


def _update_adr_index(adr_dir: Path) -> Path:
    index_path = _index_path(adr_dir)
    adr_files = sorted(adr_dir.glob("[0-9][0-9][0-9][0-9]-*.md"))
    rows = ["# Architecture Decision Records", "", INDEX_START, "", "| ID | Title | File |", "|---|---|---|"]
    for f in adr_files:
        m = re.match(r"^(\d{4})-(.+)\.md$", f.name)
        adr_id = m.group(1) if m else "----"
        title_line = ""
        try:
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.startswith("# "):
                    title_line = line[2:].strip()
                    break
        except OSError:
            pass
        display_title = title_line or f.stem
        rel = f.relative_to(index_path.parent).as_posix()
        rows.append(f"| {adr_id} | {display_title} | [{f.name}]({rel}) |")
    rows.extend(["", INDEX_END, ""])
    generated_block = "\n".join(rows[2:])

    if index_path.is_file():
        existing = index_path.read_text(encoding="utf-8")
        if INDEX_START in existing and INDEX_END in existing:
            pattern = re.compile(re.escape(INDEX_START) + r".*?" + re.escape(INDEX_END), re.DOTALL)
            # A function, because a plain replacement string would interpret backslashes in titles.
            updated = pattern.sub(lambda _: generated_block.strip(), existing, count=1)
        else:
            updated = existing.rstrip() + "\n\n" + generated_block
    else:
        index_path.parent.mkdir(parents=True, exist_ok=True)
        updated = "\n".join(rows)

    index_path.write_text(updated, encoding="utf-8")
    return index_path


def cmd_adr_new(
    target: Path,
    title: str,
    status: str = "proposed",
    adr_rel_dir: str = "docs/architecture/ADRs",
    dry_run: bool = False,
) -> dict[str, Any]:
    target = target.resolve()
    adr_dir = checked_path(target, adr_rel_dir)
    index_path = checked_path(target, _index_path(adr_dir))
    existing_ids: list[int] = []
    if adr_dir.is_dir():
        for f in adr_dir.glob("[0-9][0-9][0-9][0-9]-*.md"):
            m = re.match(r"^(\d{4})-", f.name)
            if m:
                existing_ids.append(int(m.group(1)))

    next_num = (max(existing_ids) + 1) if existing_ids else 1
    adr_id = f"{next_num:04d}"
    filename = f"{adr_id}-{_slugify(title)}.md"
    out_path = adr_dir / filename
    if out_path.exists():
        raise FileExistsError(f"ADR file already exists: {out_path}")

    today = dt.date.today().isoformat()
    content = (
        _load_adr_template()
        .replace("{{ID}}", adr_id)
        .replace("{{TITLE}}", title.strip())
        .replace("{{STATUS}}", status.strip())
        .replace("{{DATE}}", today)
    )

    if not dry_run:
        adr_dir.mkdir(parents=True, exist_ok=True)
        with out_path.open("x", encoding="utf-8") as handle:  # "x" never follows or overwrites a link
            handle.write(content)
        index_path = _update_adr_index(adr_dir)

    return {
        "adr_id": adr_id,
        "file": str(out_path),
        "index_file": str(index_path),
        "dry_run": dry_run,
    }


def _sections(text: str) -> list[tuple[str, str]]:
    """(lowercased heading, body) for every `## ` section, HTML comments removed."""
    parts = re.split(r"(?m)^\s*##\s+(.*)$", re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL))
    return [(h.strip().lower(), body.strip()) for h, body in zip(parts[1::2], parts[2::2])]


def _section_errors(text: str, required: list[tuple[str, str]]) -> list[str]:
    errors: list[str] = []
    for label, pattern in required:
        bodies = [body for heading, body in _sections(text) if re.search(pattern, heading)]
        if not bodies:
            errors.append(f"Missing required section: {label}")
        elif not any(bodies):
            errors.append(f"Empty required section: {label}")
    return errors


def _template_leftovers(text: str, template_name: str) -> list[str]:
    """Placeholders of the template that are still in the document, word for word."""
    template = (Path(__file__).resolve().parent.parent / "assets" / template_name).read_text(encoding="utf-8")
    body = re.sub(r"<!--.*?-->", "", template, flags=re.DOTALL)
    # `[MVP+]`-style tags are in backticks and may stay; [instructions] and "a | b | c" choices may not.
    marks = re.findall(r"(?<!`)\[[^\]\n]{3,}\]|\{\{\w+\}\}", body)
    marks += re.findall(r"(?m)^- \*\*[^*\n]+:\*\* ([^\[\n]+ \| [^\n]+)$", body)
    return [f"Unresolved placeholder '{mark}' found" for mark in dict.fromkeys(marks) if mark in text]


def _metadata(text: str, name: str) -> str:
    match = re.search(rf"(?im)^\s*-\s*\*\*{name}:\*\*\s*`?(\w+)", text)
    return match.group(1).lower() if match else ""


def _table_rows(text: str) -> list[list[str]]:
    rows = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("|")]
    cells = [[c.strip() for c in re.split(r"(?<!\\)\|", row)[1:]] for row in rows]
    # A closing "|" leaves one empty item behind; it is not a cell.
    return [c[:-1] if c and not c[-1] else c for c in cells]


def cmd_adr_check(target: Path, adr_rel_dir: str = "docs/architecture/ADRs") -> dict[str, Any]:
    target = target.resolve()
    adr_dir = (target / adr_rel_dir).resolve()
    if not adr_dir.is_dir():
        return {
            "valid": True,
            "adr_count": 0,
            "errors": [],
            "warnings": [f"ADR directory not found: {adr_dir}"],
        }

    adr_files = sorted(adr_dir.glob("[0-9][0-9][0-9][0-9]-*.md"))
    errors: list[dict[str, str]] = []
    warnings: list[str] = []

    index_path = _index_path(adr_dir)
    index_text = index_path.read_text(encoding="utf-8") if index_path.is_file() else ""
    if not index_path.is_file() and adr_files:
        errors.append({"file": str(index_path), "message": "Missing ADR index.md"})

    for f in adr_files:
        text = f.read_text(encoding="utf-8")
        for message in _section_errors(text, REQUIRED_ADR_HEADINGS) + _template_leftovers(text, "adr-template.md"):
            errors.append({"file": f.name, "message": message})

        tradeoff_body = "\n".join(body for h, body in _sections(text) if re.search(r"trade-?off analysis", h))
        for facet_label, pattern in REQUIRED_FACETS:
            # The facet must start its line, so "Disadvantages" does not count as "Advantages".
            if not re.search(rf"(?im)^[\W_]*(?:{pattern})\b", tradeoff_body):
                errors.append({"file": f.name, "message": f"Missing trade-off facet in Trade-off Analysis: {facet_label}"})
            elif any(
                re.match(rf"(?i)[\W_]*(?:{pattern})\b", cells[0]) and not all(cells[1:])
                for cells in _table_rows(tradeoff_body)
                if len(cells) > 1
            ):
                errors.append({"file": f.name, "message": f"Empty trade-off table cells for facet: {facet_label}"})

        for marker in ("TODO", "[FILL", "{{", "[State ", "[Driver ", "[Describe ", "[Boundary ", "[Concrete ", "[Chosen "):
            if marker in text:
                errors.append({"file": f.name, "message": f"Unresolved placeholder '{marker}' found"})

        if index_path.is_file() and f.name not in index_text:
            errors.append({"file": f.name, "message": f"ADR '{f.name}' is not listed in index.md"})

    return {
        "valid": len(errors) == 0,
        "adr_count": len(adr_files),
        "errors": errors,
        "warnings": warnings,
    }


def cmd_blueprint_check(file_path: Path) -> dict[str, Any]:
    file_path = file_path.resolve()
    if not file_path.is_file():
        return {"valid": False, "file": str(file_path), "errors": ["Blueprint file not found"]}
    text = file_path.read_text(encoding="utf-8")
    errors = _template_leftovers(text, "blueprint-template.md")
    tier, domain = _metadata(text, "Tier"), _metadata(text, "Domain")
    if tier not in ALL_TIERS:
        errors.append("Missing '- **Tier:** mvp | growth | scale' (one value): required sections depend on it")
        tier = "mvp"
    domain = domain if domain in ALL_DOMAINS else "saas"
    errors += _section_errors(
        text,
        [(label, pat) for label, pat, tiers, domains in REQUIRED_BLUEPRINT_HEADINGS if tier in tiers and domain in domains],
    )
    for cells in _table_rows(text):
        if len(cells) > 1 and not any(cells[1:]):
            errors.append(f"Unanswered table row: '{cells[0]}'")
    for marker in ("TODO", "[FILL", "{{", "[What ", "[e.g."):
        if marker in text:
            errors.append(f"Unresolved placeholder '{marker}' found")
    return {"valid": len(errors) == 0, "file": str(file_path), "errors": errors}


def cmd_review_check(file_path: Path) -> dict[str, Any]:
    file_path = file_path.resolve()
    if not file_path.is_file():
        return {"valid": False, "file": str(file_path), "errors": ["Review report not found"]}
    text = file_path.read_text(encoding="utf-8")
    errors = _section_errors(text, REQUIRED_REVIEW_HEADINGS) + _template_leftovers(text, "review-report-template.md")

    verdict_match = re.search(r"(?im)^\s*-\s*\*\*Verdict:\*\*\s*\*{0,2}(NO-GO|CONDITIONAL-GO|GO)\*{0,2}", text)
    if not verdict_match:
        errors.append("Missing explicit verdict (GO, CONDITIONAL-GO, or NO-GO)")
    else:
        verdict = verdict_match.group(1).upper()
        # "HIGH (resolved)" in the Severity cell marks a finding that no longer counts.
        open_severities = {
            cells[0].strip("*` ").upper() for cells in _table_rows(text) if any(cells[1:])
        }
        if "BLOCKER" in open_severities and verdict != "NO-GO":
            errors.append(f"Populated BLOCKER finding requires NO-GO verdict, got {verdict}")
        elif "HIGH" in open_severities and verdict == "GO":
            errors.append("Unresolved HIGH finding does not allow a GO verdict")

    if re.search(r"\b\d+\s*/\s*10\b", text):
        errors.append("Unanchored 0-10 score detected; use GO/CONDITIONAL-GO/NO-GO rubric instead")

    return {"valid": len(errors) == 0, "file": str(file_path), "errors": errors}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Architecture helper CLI for system-architect")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Scan repository stack and architecture docs")
    p_scan.add_argument("--target", default=".", help="Target repository path")
    p_scan.add_argument("--json", action="store_true", help="Output JSON")

    p_new = sub.add_parser("adr-new", help="Create a new numbered ADR and update index.md")
    p_new.add_argument("--target", default=".", help="Target repository path")
    p_new.add_argument("--title", required=True, help="ADR title")
    p_new.add_argument("--status", default="proposed", help="ADR status (default: proposed)")
    p_new.add_argument("--dir", default="docs/architecture/ADRs", help="ADR directory relative to target")
    p_new.add_argument("--dry-run", action="store_true", help="Compute without writing files")
    p_new.add_argument("--json", action="store_true", help="Output JSON")

    p_check = sub.add_parser("adr-check", help="Validate ADRs and index synchronization")
    p_check.add_argument("--target", default=".", help="Target repository path")
    p_check.add_argument("--dir", default="docs/architecture/ADRs", help="ADR directory relative to target")
    p_check.add_argument("--json", action="store_true", help="Output JSON")

    p_bound = sub.add_parser("boundary-check", help="Check file sizes, cycles, and domain inward boundaries")
    p_bound.add_argument("--target", default=".", help="Target repository path")
    p_bound.add_argument("--max-lines", type=int, default=500, help="HIGH line threshold (default: 500)")
    p_bound.add_argument("--critical-lines", type=int, default=1000, help="BLOCKER line threshold (default: 1000)")
    p_bound.add_argument(
        "--changed-since",
        metavar="REF",
        help="Count only problems in files changed since this git ref (e.g. origin/main); list the others separately",
    )
    p_bound.add_argument("--strict-exit", action="store_true", help="Exit 1 on WARN as well as FAIL")
    p_bound.add_argument("--json", action="store_true", help="Output JSON")

    p_bp = sub.add_parser("blueprint-check", help="Validate a blueprint markdown file")
    p_bp.add_argument("--file", required=True, help="Path to blueprint markdown file")
    p_bp.add_argument("--json", action="store_true", help="Output JSON")

    p_rev = sub.add_parser("review-check", help="Validate a guardrail review report markdown file")
    p_rev.add_argument("--file", required=True, help="Path to review report markdown file")
    p_rev.add_argument("--json", action="store_true", help="Output JSON")

    args = parser.parse_args(argv)
    try:
        if args.command == "scan":
            res = cmd_scan(Path(args.target))
            print(json.dumps(res, indent=2))
            return 0
        if args.command == "adr-new":
            res = cmd_adr_new(Path(args.target), args.title, args.status, args.dir, args.dry_run)
            print(json.dumps(res, indent=2))
            return 0
        if args.command == "adr-check":
            res = cmd_adr_check(Path(args.target), args.dir)
            print(json.dumps(res, indent=2))
            return 0 if res["valid"] else 1
        if args.command == "boundary-check":
            res = cmd_boundary_check(Path(args.target), args.max_lines, args.critical_lines, args.changed_since)
            print(json.dumps(res, indent=2))
            if res["overall_status"] == "NOT_ANALYZED":
                return 2
            if res["overall_status"] == "FAIL":
                return 1
            if args.strict_exit and res["overall_status"] == "WARN":
                return 1
            return 0
        if args.command == "blueprint-check":
            res = cmd_blueprint_check(Path(args.file))
            print(json.dumps(res, indent=2))
            return 0 if res["valid"] else 1
        if args.command == "review-check":
            res = cmd_review_check(Path(args.file))
            print(json.dumps(res, indent=2))
            return 0 if res["valid"] else 1
    except Exception as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
