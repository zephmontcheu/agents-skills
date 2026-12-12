#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Run multi-skill routing and collision evaluation against a skill catalog."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.adapters import HarnessAdapter, get_adapter  # noqa: E402
from scripts.utils import parse_skill_md  # noqa: E402


def load_catalog(catalog_path: Path | str) -> list[dict[str, str]]:
    """Load a skill catalog from a directory of <skill>/SKILL.md or a JSON file."""
    path = Path(catalog_path)
    if not path.exists():
        raise FileNotFoundError(f"Catalog path does not exist: {path}")

    entries: list[dict[str, str]] = []
    if path.is_dir():
        for child in sorted(path.iterdir()):
            if not child.is_dir():
                continue
            skill_md = child / "SKILL.md"
            if not skill_md.is_file():
                continue
            name, description, _ = parse_skill_md(child)
            entries.append(
                {
                    "name": name or child.name,
                    "description": description,
                }
            )
        return entries

    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("skills"), list):
        raw_list = raw["skills"]
    elif isinstance(raw, list):
        raw_list = raw
    else:
        raise ValueError(
            f"Catalog JSON must be a list of {{name, description}} objects: {path}"
        )

    for item in raw_list:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        entries.append(
            {
                "name": name,
                "description": str(item.get("description", "")),
            }
        )
    return entries


def build_deduplicated_catalog(
    target_name: str,
    target_description: str,
    catalog_entries: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Merge target skill with catalog entries, deduplicating by skill name.

    The target skill from --skill-path overrides any entry with the same name.
    """
    merged: list[dict[str, str]] = [
        {"name": target_name, "description": target_description}
    ]
    seen: set[str] = {target_name}
    for entry in catalog_entries:
        cname = str(entry.get("name", "")).strip()
        if not cname or cname in seen:
            continue
        merged.append(
            {
                "name": cname,
                "description": str(entry.get("description", "")),
            }
        )
        seen.add(cname)
    return merged


def _classify_collision(
    target_skill: str,
    expected_skill: str | None,
    actual_skill: str | None,
) -> str:
    """Classify a routing mismatch into a descriptive collision type."""
    if expected_skill == target_skill:
        if actual_skill is None:
            return "missed_target"
        return "lost_to_neighbor"
    if actual_skill == target_skill:
        return "false_positive_steal"
    if expected_skill is None and actual_skill is not None:
        return "false_positive_neighbor"
    if actual_skill is None:
        return "missed_neighbor"
    return "neighbor_collision"


def _label(skill: str | None) -> str:
    return skill if skill is not None else "none"


def run_routing_eval(
    cases: list[dict[str, Any]],
    target_skill: str,
    target_description: str,
    catalog_entries: list[dict[str, str]],
    harness: str = "mock",
    model: str | None = None,
    runs_per_query: int = 1,
    timeout: int = 30,
    num_workers: int = 4,
    project_root: Path | None = None,
    mock_config: Path | str | None = None,
    adapter: HarnessAdapter | None = None,
) -> dict[str, Any]:
    """Execute routing evaluation cases against a deduplicated skill catalog."""
    active_adapter = adapter or get_adapter(harness, mock_rules=mock_config)
    dedup_catalog = build_deduplicated_catalog(
        target_skill, target_description, catalog_entries
    )
    catalog_skill_names = [item["name"] for item in dedup_catalog]
    effective_root = project_root or Path.cwd()
    runs = max(1, int(runs_per_query))

    # Execute each (case_idx, run_idx) pair
    raw_runs: dict[int, list[str | None]] = {idx: [] for idx in range(len(cases))}
    case_errors: dict[int, list[str]] = {idx: [] for idx in range(len(cases))}
    error_runs = 0

    def _exec_one(case_query: str) -> tuple[str | None, str | None]:
        outcome = active_adapter.run_trigger_query(
            query=case_query,
            skill_name=target_skill,
            skill_description=target_description,
            timeout=timeout,
            project_root=effective_root,
            model=model,
            catalog_skills=dedup_catalog,
        )
        if outcome.error:
            print(f"Warning: routing CLI error: {outcome.error}", file=sys.stderr)
        if not outcome.triggered:
            return None, outcome.error
        return outcome.triggered_skill, outcome.error

    max_workers = max(1, int(num_workers))
    if max_workers == 1 or len(cases) * runs <= 1:
        for idx, case in enumerate(cases):
            query = str(case["query"])
            for _ in range(runs):
                try:
                    trig, err = _exec_one(query)
                    raw_runs[idx].append(trig)
                    if err:
                        error_runs += 1
                        case_errors[idx].append(err)
                except Exception as exc:
                    print(f"Warning: routing query failed: {exc}", file=sys.stderr)
                    raw_runs[idx].append(None)
                    error_runs += 1
                    case_errors[idx].append(str(exc))
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {}
            for idx, case in enumerate(cases):
                query = str(case["query"])
                for r_idx in range(runs):
                    fut = executor.submit(_exec_one, query)
                    future_map[fut] = (idx, r_idx)
            ordered_results: dict[tuple[int, int], tuple[str | None, str | None]] = {}
            for fut in as_completed(future_map):
                key = future_map[fut]
                try:
                    ordered_results[key] = fut.result()
                except Exception as exc:
                    print(f"Warning: routing query failed: {exc}", file=sys.stderr)
                    ordered_results[key] = (None, str(exc))
            for idx in range(len(cases)):
                for r_idx in range(runs):
                    trig, err = ordered_results[(idx, r_idx)]
                    raw_runs[idx].append(trig)
                    if err:
                        error_runs += 1
                        case_errors[idx].append(err)

    results: list[dict[str, Any]] = []
    collisions: list[dict[str, Any]] = []
    confusion_matrix: dict[str, dict[str, int]] = {}

    tp_target = 0
    fp_target = 0
    fn_target = 0

    for idx, case in enumerate(cases):
        case_id = str(case.get("id", f"case-{idx + 1}"))
        query = str(case["query"])
        expected_skill = case.get("expected_skill")
        if expected_skill is not None:
            expected_skill = str(expected_skill)

        has_acceptable = (
            "acceptable_skills" in case and case["acceptable_skills"] is not None
        )
        if has_acceptable:
            acceptable = [
                None if s is None else str(s) for s in case["acceptable_skills"]
            ]
        else:
            acceptable = [expected_skill]

        run_outcomes = raw_runs[idx]
        # Majority decision across runs (Counter preserves insertion order on ties)
        actual_skill = Counter(run_outcomes).most_common(1)[0][0] if run_outcomes else None
        actual_skills: list[str] = []
        for s in run_outcomes:
            if s is not None and s not in actual_skills:
                actual_skills.append(s)

        passed = actual_skill in acceptable

        exp_lbl = _label(expected_skill)
        act_lbl = _label(actual_skill)
        confusion_matrix.setdefault(exp_lbl, {})
        confusion_matrix[exp_lbl][act_lbl] = (
            confusion_matrix[exp_lbl].get(act_lbl, 0) + 1
        )

        # Target skill precision/recall tracking
        target_is_acceptable = target_skill in acceptable
        if actual_skill == target_skill:
            if target_is_acceptable:
                tp_target += 1
            else:
                fp_target += 1
        elif not passed and target_is_acceptable and expected_skill == target_skill:
            fn_target += 1

        collision_type: str | None = None
        if not passed:
            collision_type = _classify_collision(
                target_skill, expected_skill, actual_skill
            )
            collisions.append(
                {
                    "case_id": case_id,
                    "query": query,
                    "expected_skill": expected_skill,
                    "actual_skill": actual_skill,
                    "type": collision_type,
                }
            )

        res_entry: dict[str, Any] = {
            "id": case_id,
            "query": query,
            "expected_skill": expected_skill,
            "actual_skill": actual_skill,
            "actual_skills": actual_skills,
            "runs": run_outcomes,
            "passed": passed,
            "collision_type": collision_type,
        }
        if case_errors[idx]:
            res_entry["errors"] = case_errors[idx]
        results.append(res_entry)

    total = len(results)
    passed_count = sum(1 for r in results if r["passed"])
    failed_count = total - passed_count

    accuracy = round(passed_count / total, 4) if total > 0 else 0.0
    if tp_target + fp_target > 0:
        target_precision = round(tp_target / (tp_target + fp_target), 4)
    else:
        target_precision = 1.0 if fn_target == 0 else 0.0

    if tp_target + fn_target > 0:
        target_recall = round(tp_target / (tp_target + fn_target), 4)
    else:
        target_recall = 1.0

    collision_rate = round(len(collisions) / total, 4) if total > 0 else 0.0

    return {
        "target_skill": target_skill,
        "harness": active_adapter.name,
        "catalog_skills": catalog_skill_names,
        "summary": {
            "total": total,
            "passed": passed_count,
            "failed": failed_count,
            "accuracy": accuracy,
            "target_precision": target_precision,
            "target_recall": target_recall,
            "collision_rate": collision_rate,
            "error_runs": error_runs,
        },
        "confusion_matrix": confusion_matrix,
        "collisions": collisions,
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run multi-skill routing and collision evaluation against a skill catalog"
    )
    parser.add_argument("--eval-set", required=True, help="Path to routing_evals.json")
    parser.add_argument("--skill-path", required=True, help="Path to target skill directory")
    parser.add_argument(
        "--catalog",
        required=True,
        help="Path to catalog directory (<skill>/SKILL.md) or JSON list",
    )
    parser.add_argument(
        "--harness",
        choices=["claude", "agy", "mock"],
        default="mock",
        help="Harness adapter to execute queries (default: mock)",
    )
    parser.add_argument("--model", default=None, help="Optional model override")
    parser.add_argument(
        "--runs-per-query",
        type=int,
        default=1,
        help="Number of runs per query (default: 1)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Timeout per query in seconds (default: 30)",
    )
    parser.add_argument(
        "--num-workers",
        type=int,
        default=4,
        help="Parallel worker count (default: 4)",
    )
    parser.add_argument(
        "--mock-config",
        default=None,
        help="Optional JSON path with mock adapter rules",
    )
    parser.add_argument("--output", default=None, help="Optional output JSON file path")
    parser.add_argument(
        "--fail-on-collision",
        action="store_true",
        help="Exit with code 1 if any routing case fails / collides",
    )
    args = parser.parse_args()

    skill_path = Path(args.skill_path)
    if not (skill_path / "SKILL.md").is_file():
        print(f"Error: SKILL.md not found at {skill_path}", file=sys.stderr)
        sys.exit(1)

    eval_path = Path(args.eval_set)
    if not eval_path.is_file():
        print(f"Error: Eval set file not found: {eval_path}", file=sys.stderr)
        sys.exit(1)

    try:
        eval_data = json.loads(eval_path.read_text(encoding="utf-8"))
        catalog_entries = load_catalog(args.catalog)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Error loading inputs: {exc}", file=sys.stderr)
        sys.exit(1)

    target_name, target_description, _ = parse_skill_md(skill_path)
    if isinstance(eval_data, dict):
        cases = eval_data.get("cases", [])
        if not target_name and eval_data.get("target_skill"):
            target_name = str(eval_data["target_skill"])
    elif isinstance(eval_data, list):
        cases = eval_data
    else:
        print("Error: routing_evals.json must be an object with 'cases' or a list", file=sys.stderr)
        sys.exit(1)

    adapter = get_adapter(args.harness, mock_rules=args.mock_config)
    probe = adapter.probe()
    if not probe.available or not probe.authenticated:
        print(
            f"Error: Harness '{args.harness}' is not ready: {probe.reason}",
            file=sys.stderr,
        )
        sys.exit(1)

    report = run_routing_eval(
        cases=cases,
        target_skill=target_name,
        target_description=target_description,
        catalog_entries=catalog_entries,
        harness=args.harness,
        model=args.model,
        runs_per_query=args.runs_per_query,
        timeout=args.timeout,
        num_workers=args.num_workers,
        project_root=Path.cwd(),
        mock_config=args.mock_config,
        adapter=adapter,
    )

    serialized = json.dumps(report, indent=2)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(serialized + "\n", encoding="utf-8")

    print(serialized)
    if args.fail_on_collision and report["summary"]["failed"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
