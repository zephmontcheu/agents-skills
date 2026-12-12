#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Run trigger evaluation for a skill description across agent harnesses.

Tests whether a skill's description causes the selected harness (Claude Code,
Antigravity CLI, or Mock) to trigger the skill for a set of queries. Outputs JSON.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.adapters import HarnessAdapter, get_adapter  # noqa: E402
from scripts.utils import parse_skill_md  # noqa: E402


def find_project_root() -> Path:
    """Find the project root by walking up from cwd looking for .claude/."""
    current = Path.cwd()
    for parent in [current, *current.parents]:
        if (parent / ".claude").is_dir():
            return parent
    return current


def _run_single_query_with_error(
    query: str,
    skill_name: str,
    skill_description: str,
    timeout: int,
    project_root: str | Path,
    model: str | None = None,
    harness: str = "claude",
    mock_config: Path | str | None = None,
    adapter: HarnessAdapter | None = None,
) -> tuple[bool, str | None]:
    """Run a single query and return (triggered_bool, error_or_none)."""
    active_adapter = adapter or get_adapter(harness, mock_rules=mock_config)
    outcome = active_adapter.run_trigger_query(
        query=query,
        skill_name=skill_name,
        skill_description=skill_description,
        timeout=timeout,
        project_root=Path(project_root),
        model=model,
    )
    if outcome.error:
        print(f"Warning: trigger query CLI error: {outcome.error}", file=sys.stderr)
    if not outcome.triggered:
        return False, outcome.error
    if outcome.triggered_skill is not None and outcome.triggered_skill != skill_name:
        return False, outcome.error
    return True, outcome.error


def run_single_query(
    query: str,
    skill_name: str,
    skill_description: str,
    timeout: int,
    project_root: str | Path,
    model: str | None = None,
    harness: str = "claude",
    mock_config: Path | str | None = None,
    adapter: HarnessAdapter | None = None,
) -> bool:
    """Run a single query and return whether the target skill was triggered."""
    triggered, _ = _run_single_query_with_error(
        query=query,
        skill_name=skill_name,
        skill_description=skill_description,
        timeout=timeout,
        project_root=project_root,
        model=model,
        harness=harness,
        mock_config=mock_config,
        adapter=adapter,
    )
    return triggered


def _normalize_list_arg(value: list[str] | list[str | None] | str | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return [str(item).strip() for item in value if item is not None and str(item).strip()]


def run_eval(
    eval_set: list[dict[str, Any]],
    skill_name: str,
    description: str,
    num_workers: int,
    timeout: int,
    project_root: Path,
    runs_per_query: int = 1,
    trigger_threshold: float = 0.5,
    model: str | None = None,
    harness: str = "claude",
    mock_config: Path | str | None = None,
    adapter: HarnessAdapter | None = None,
    harnesses: list[str] | str | None = None,
    models: list[str | None] | str | None = None,
) -> dict[str, Any]:
    """Run the full eval set and return results."""
    if harnesses is not None or models is not None:
        harness_list = _normalize_list_arg(harnesses) if harnesses is not None else [harness]
        model_list: list[str | None] = (
            _normalize_list_arg(models) if models is not None else [model]
        )
        return _run_matrix_eval(
            eval_set=eval_set,
            skill_name=skill_name,
            description=description,
            num_workers=num_workers,
            timeout=timeout,
            project_root=project_root,
            runs_per_query=runs_per_query,
            trigger_threshold=trigger_threshold,
            harnesses=harness_list or [harness],
            models=model_list or [model],
            mock_config=mock_config,
        )

    active_adapter = adapter or get_adapter(harness, mock_rules=mock_config)
    results: list[dict[str, Any]] = []
    item_triggers: dict[int, list[bool]] = {idx: [] for idx in range(len(eval_set))}
    item_errors: dict[int, list[str]] = {idx: [] for idx in range(len(eval_set))}
    error_runs = 0

    max_workers = max(1, num_workers)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_info = {}
        for idx, item in enumerate(eval_set):
            for run_idx in range(runs_per_query):
                future = executor.submit(
                    _run_single_query_with_error,
                    item["query"],
                    skill_name,
                    description,
                    timeout,
                    project_root,
                    model,
                    harness,
                    mock_config,
                    active_adapter,
                )
                future_to_info[future] = (idx, run_idx)

        for future in as_completed(future_to_info):
            idx, _ = future_to_info[future]
            try:
                trig, err = future.result()
                item_triggers[idx].append(bool(trig))
                if err:
                    error_runs += 1
                    item_errors[idx].append(err)
            except Exception as e:
                print(f"Warning: query failed: {e}", file=sys.stderr)
                item_triggers[idx].append(False)
                error_runs += 1
                item_errors[idx].append(str(e))

    for idx, item in enumerate(eval_set):
        query = item["query"]
        triggers = item_triggers[idx]
        trigger_rate = sum(triggers) / len(triggers) if triggers else 0.0
        should_trigger = bool(item["should_trigger"])
        if should_trigger:
            did_pass = trigger_rate >= trigger_threshold
        else:
            did_pass = trigger_rate < trigger_threshold
        entry: dict[str, Any] = {
            "query": query,
            "should_trigger": should_trigger,
            "trigger_rate": trigger_rate,
            "triggers": sum(triggers),
            "runs": len(triggers),
            "pass": did_pass,
        }
        if item_errors[idx]:
            entry["errors"] = item_errors[idx]
        results.append(entry)

    passed = sum(1 for r in results if r["pass"])
    total = len(results)

    return {
        "skill_name": skill_name,
        "description": description,
        "results": results,
        "summary": {
            "total": total,
            "passed": passed,
            "failed": total - passed,
            "error_runs": error_runs,
        },
    }


def _run_matrix_eval(
    eval_set: list[dict[str, Any]],
    skill_name: str,
    description: str,
    num_workers: int,
    timeout: int,
    project_root: Path,
    runs_per_query: int,
    trigger_threshold: float,
    harnesses: list[str],
    models: list[str | None],
    mock_config: Path | str | None,
) -> dict[str, Any]:
    """Run eval across multiple harness/model pairs, skipping unavailable adapters."""
    harness_results: list[dict[str, Any]] = []
    first_completed: dict[str, Any] | None = None

    for harness_name in harnesses:
        for model_name in models:
            adapter = get_adapter(harness_name, mock_rules=mock_config)
            probe = adapter.probe()
            if not probe.available or not probe.authenticated:
                harness_results.append(
                    {
                        "harness": harness_name,
                        "model": model_name,
                        "status": "skipped",
                        "skip_reason": probe.reason,
                        "summary": None,
                        "results": [],
                    }
                )
                continue

            single_out = run_eval(
                eval_set=eval_set,
                skill_name=skill_name,
                description=description,
                num_workers=num_workers,
                timeout=timeout,
                project_root=project_root,
                runs_per_query=runs_per_query,
                trigger_threshold=trigger_threshold,
                model=model_name,
                harness=harness_name,
                mock_config=mock_config,
                adapter=adapter,
            )
            entry = {
                "harness": harness_name,
                "model": model_name,
                "status": "completed",
                "skip_reason": None,
                "summary": single_out["summary"],
                "results": single_out["results"],
            }
            harness_results.append(entry)
            if first_completed is None:
                first_completed = single_out

    if first_completed is not None:
        base_results = first_completed["results"]
        base_summary = first_completed["summary"]
    else:
        base_results = []
        base_summary = {
            "total": len(eval_set),
            "passed": 0,
            "failed": len(eval_set),
        }

    return {
        "skill_name": skill_name,
        "description": description,
        "results": base_results,
        "summary": base_summary,
        "harness_results": harness_results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run trigger evaluation for a skill description")
    parser.add_argument("--eval-set", required=True, help="Path to eval set JSON file")
    parser.add_argument("--skill-path", required=True, help="Path to skill directory")
    parser.add_argument("--description", default=None, help="Override description to test")
    parser.add_argument("--num-workers", type=int, default=10, help="Number of parallel workers")
    parser.add_argument("--timeout", type=int, default=30, help="Timeout per query in seconds")
    parser.add_argument("--runs-per-query", type=int, default=3, help="Number of runs per query")
    parser.add_argument("--trigger-threshold", type=float, default=0.5, help="Trigger rate threshold")
    parser.add_argument("--model", default=None, help="Model to use for harness execution")
    parser.add_argument(
        "--harness",
        choices=["claude", "agy", "mock"],
        default="claude",
        help="Target harness adapter (default: claude)",
    )
    parser.add_argument(
        "--harnesses",
        default=None,
        help="Comma-separated list of harnesses for cross-harness comparison (e.g. claude,agy,mock)",
    )
    parser.add_argument(
        "--models",
        default=None,
        help="Comma-separated list of models for cross-model comparison (e.g. sonnet,haiku)",
    )
    parser.add_argument(
        "--mock-config",
        default=None,
        help="Optional JSON path with mock adapter rules",
    )
    parser.add_argument("--verbose", action="store_true", help="Print progress to stderr")
    args = parser.parse_args()

    eval_set = json.loads(Path(args.eval_set).read_text(encoding="utf-8"))
    skill_path = Path(args.skill_path)

    if not (skill_path / "SKILL.md").exists():
        print(f"Error: No SKILL.md found at {skill_path}", file=sys.stderr)
        sys.exit(1)

    name, original_description, _ = parse_skill_md(skill_path)
    description = args.description or original_description
    project_root = find_project_root()

    if args.verbose:
        print(f"Evaluating: {description}", file=sys.stderr)

    if args.harnesses or args.models:
        harnesses = (
            [h.strip() for h in args.harnesses.split(",") if h.strip()]
            if args.harnesses
            else [args.harness]
        )
        models: list[str | None] = (
            [m.strip() for m in args.models.split(",") if m.strip()]
            if args.models
            else [args.model]
        )
        output = _run_matrix_eval(
            eval_set=eval_set,
            skill_name=name,
            description=description,
            num_workers=args.num_workers,
            timeout=args.timeout,
            project_root=project_root,
            runs_per_query=args.runs_per_query,
            trigger_threshold=args.trigger_threshold,
            harnesses=harnesses,
            models=models,
            mock_config=args.mock_config,
        )
    else:
        adapter = get_adapter(args.harness, mock_rules=args.mock_config)
        probe = adapter.probe()
        if not probe.available or not probe.authenticated:
            print(
                f"Error: Harness '{args.harness}' is not ready: {probe.reason}",
                file=sys.stderr,
            )
            sys.exit(1)
        output = run_eval(
            eval_set=eval_set,
            skill_name=name,
            description=description,
            num_workers=args.num_workers,
            timeout=args.timeout,
            project_root=project_root,
            runs_per_query=args.runs_per_query,
            trigger_threshold=args.trigger_threshold,
            model=args.model,
            harness=args.harness,
            mock_config=args.mock_config,
            adapter=adapter,
        )

    if args.verbose:
        summary = output["summary"]
        print(f"Results: {summary['passed']}/{summary['total']} passed", file=sys.stderr)
        for r in output["results"]:
            status = "PASS" if r["pass"] else "FAIL"
            rate_str = f"{r['triggers']}/{r['runs']}"
            print(
                f"  [{status}] rate={rate_str} expected={r['should_trigger']}: {r['query'][:70]}",
                file=sys.stderr,
            )

    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
