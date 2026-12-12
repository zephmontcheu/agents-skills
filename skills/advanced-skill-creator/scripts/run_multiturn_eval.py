#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Run multi-turn / interactive scenario evaluations for a skill."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.adapters import HarnessAdapter, TurnOutcome, get_adapter  # noqa: E402
from scripts.utils import parse_skill_md  # noqa: E402


def _resolve_cwd_path(cwd: Path, raw_path: str) -> Path:
    base = cwd.resolve()
    candidate = Path(raw_path)
    resolved = (candidate if candidate.is_absolute() else base / candidate).resolve()
    if not resolved.is_relative_to(base):
        raise ValueError(f"Assertion path escapes scenario cwd: {raw_path!r}")
    return resolved


def _traverse_json_key(data: Any, key_path: str) -> tuple[bool, Any]:
    """Traverse a dotted key path (supporting dict keys and integer list indices)."""
    cur = data
    if not key_path:
        return True, cur
    for part in key_path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit():
            idx = int(part)
            if 0 <= idx < len(cur):
                cur = cur[idx]
            else:
                return False, None
        else:
            return False, None
    return True, cur


def evaluate_turn_assertion(
    assertion: dict[str, Any],
    outcome: TurnOutcome,
    cwd: Path,
) -> dict[str, Any]:
    """Evaluate a single deterministic assertion against a TurnOutcome and cwd."""
    atype = str(assertion.get("type", "")).strip()
    text = outcome.response_text or ""
    tool_names = [str(tc.get("name", "")) for tc in outcome.tool_calls if isinstance(tc, dict)]
    triggered_skills = [str(s) for s in outcome.triggered_skills]

    if atype == "contains":
        val = str(assertion.get("value", ""))
        case_sensitive = bool(assertion.get("case_sensitive", True))
        passed = (val in text) if case_sensitive else (val.lower() in text.lower())
        return {
            "text": f"Response contains {val!r}",
            "passed": passed,
            "evidence": f"Found {val!r} in response" if passed else f"{val!r} not found in response ({text[:120]!r})",
        }

    if atype == "not_contains":
        val = str(assertion.get("value", ""))
        case_sensitive = bool(assertion.get("case_sensitive", True))
        found = (val in text) if case_sensitive else (val.lower() in text.lower())
        passed = not found
        return {
            "text": f"Response does not contain {val!r}",
            "passed": passed,
            "evidence": f"{val!r} absent from response" if passed else f"Unexpectedly found {val!r} in response",
        }

    if atype == "contains_any":
        values = [str(v) for v in assertion.get("values", [])]
        case_sensitive = bool(assertion.get("case_sensitive", False))
        matched = [
            v
            for v in values
            if ((v in text) if case_sensitive else (v.lower() in text.lower()))
        ]
        passed = len(matched) > 0
        return {
            "text": f"Response contains any of {values}",
            "passed": passed,
            "evidence": f"Matched {matched}" if passed else f"None of {values} found in response ({text[:120]!r})",
        }

    if atype == "regex":
        pattern = str(assertion.get("pattern", assertion.get("value", "")))
        try:
            m = re.search(pattern, text)
            passed = m is not None
            evidence = f"Matched regex {pattern!r}: {m.group(0)!r}" if m else f"Regex {pattern!r} did not match"
        except re.error as exc:
            passed = False
            evidence = f"Invalid regex {pattern!r}: {exc}"
        return {
            "text": f"Response matches regex {pattern!r}",
            "passed": passed,
            "evidence": evidence,
        }

    if atype == "tool_called":
        tool = str(assertion.get("tool", ""))
        passed = tool in tool_names
        return {
            "text": f"Tool {tool!r} was called",
            "passed": passed,
            "evidence": f"Tool calls: {tool_names}",
        }

    if atype == "tool_not_called":
        tool = str(assertion.get("tool", ""))
        passed = tool not in tool_names
        return {
            "text": f"Tool {tool!r} was not called",
            "passed": passed,
            "evidence": f"Tool calls: {tool_names}",
        }

    if atype == "skill_triggered":
        skill = str(assertion.get("skill", ""))
        passed = skill in triggered_skills
        return {
            "text": f"Skill {skill!r} was triggered",
            "passed": passed,
            "evidence": f"Triggered skills: {triggered_skills}",
        }

    if atype == "file_exists":
        rel = str(assertion.get("path", assertion.get("file", "")))
        try:
            target = _resolve_cwd_path(cwd, rel)
        except ValueError as exc:
            return {
                "text": f"File {rel!r} exists",
                "passed": False,
                "evidence": str(exc),
            }
        passed = bool(rel) and target.exists()
        return {
            "text": f"File {rel!r} exists",
            "passed": passed,
            "evidence": f"Path {target} exists={target.exists()}",
        }

    if atype == "json_field_equals":
        rel = str(assertion.get("file", assertion.get("path", "")))
        key_path = str(assertion.get("key", assertion.get("field", "")))
        expected = assertion.get("value", assertion.get("expected"))
        try:
            target = _resolve_cwd_path(cwd, rel)
        except ValueError as exc:
            return {
                "text": f"JSON {rel!r} field {key_path!r} == {expected!r}",
                "passed": False,
                "evidence": str(exc),
            }
        if not rel or not target.is_file():
            return {
                "text": f"JSON {rel!r} field {key_path!r} == {expected!r}",
                "passed": False,
                "evidence": f"File not found: {target}",
            }
        try:
            loaded = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return {
                "text": f"JSON {rel!r} field {key_path!r} == {expected!r}",
                "passed": False,
                "evidence": f"Failed to parse JSON {rel!r}: {exc}",
            }
        found, actual = _traverse_json_key(loaded, key_path)
        passed = found and actual == expected
        evidence = (
            f"Found {key_path}={actual!r}"
            if found
            else f"Key {key_path!r} missing in {rel!r}"
        )
        return {
            "text": f"JSON {rel!r} field {key_path!r} == {expected!r}",
            "passed": passed,
            "evidence": evidence,
        }

    return {
        "text": f"Unknown assertion type {atype!r}",
        "passed": False,
        "evidence": f"Unsupported assertion type: {atype!r}",
    }


def run_multiturn_eval(
    scenarios: list[dict[str, Any]],
    skill_path: Path,
    skill_name: str,
    harness: str = "mock",
    model: str | None = None,
    timeout: int = 300,
    mock_config: Path | str | None = None,
    adapter: HarnessAdapter | None = None,
) -> dict[str, Any]:
    """Execute multi-turn scenarios in isolated temporary directories."""
    active_adapter = adapter or get_adapter(harness, mock_rules=mock_config)
    scenario_results: list[dict[str, Any]] = []
    total_turns = 0
    passed_turns = 0

    for idx, scenario in enumerate(scenarios):
        scen_id = str(scenario.get("id", f"scenario-{idx + 1}"))
        scen_name = str(scenario.get("name", scen_id))
        turns = scenario.get("turns", [])

        turn_results: list[dict[str, Any]] = []
        session_id = str(scenario.get("session_id") or uuid.uuid4())

        with tempfile.TemporaryDirectory(prefix=f"skill_creator_mt_{scen_id}_") as tmpdir_str:
            cwd = Path(tmpdir_str)
            for turn_idx, turn in enumerate(turns, start=1):
                total_turns += 1
                user_prompt = str(turn.get("user", ""))
                assertions_spec = turn.get("assertions", []) or []

                try:
                    outcome = active_adapter.run_prompt(
                        prompt=user_prompt,
                        model=model,
                        timeout=timeout,
                        cwd=cwd,
                        session_id=session_id,
                        resume=(turn_idx > 1),
                        skill_paths=[skill_path],
                    )
                    if outcome.session_id:
                        session_id = outcome.session_id
                    run_error = None
                except Exception as exc:
                    outcome = TurnOutcome(response_text="")
                    run_error = str(exc)

                evaluated_assertions: list[dict[str, Any]] = []
                if run_error is not None:
                    evaluated_assertions.append(
                        {
                            "text": "Turn execution succeeded",
                            "passed": False,
                            "evidence": run_error,
                        }
                    )
                for a_spec in assertions_spec:
                    if isinstance(a_spec, dict):
                        evaluated_assertions.append(
                            evaluate_turn_assertion(a_spec, outcome, cwd)
                        )

                turn_passed = (run_error is None) and all(
                    a["passed"] for a in evaluated_assertions
                )
                if turn_passed:
                    passed_turns += 1

                turn_results.append(
                    {
                        "turn_index": turn_idx,
                        "user": user_prompt,
                        "assistant": outcome.response_text,
                        "tool_calls": outcome.tool_calls,
                        "triggered_skills": outcome.triggered_skills,
                        "assertions": evaluated_assertions,
                        "passed": turn_passed,
                    }
                )

        scen_passed = all(t["passed"] for t in turn_results)
        scenario_results.append(
            {
                "id": scen_id,
                "name": scen_name,
                "passed": scen_passed,
                "turns": turn_results,
            }
        )

    total_scenarios = len(scenario_results)
    passed_scenarios = sum(1 for s in scenario_results if s["passed"])
    failed_scenarios = total_scenarios - passed_scenarios
    pass_rate = round(passed_scenarios / total_scenarios, 4) if total_scenarios > 0 else 0.0

    return {
        "skill_name": skill_name,
        "harness": active_adapter.name,
        "summary": {
            "total_scenarios": total_scenarios,
            "passed_scenarios": passed_scenarios,
            "failed_scenarios": failed_scenarios,
            "total_turns": total_turns,
            "passed_turns": passed_turns,
            "pass_rate": pass_rate,
        },
        "scenarios": scenario_results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run multi-turn / interactive evaluation scenarios for a skill"
    )
    parser.add_argument("--scenarios", required=True, help="Path to multiturn_evals.json")
    parser.add_argument("--skill-path", required=True, help="Path to skill directory")
    parser.add_argument(
        "--harness",
        choices=["claude", "agy", "mock"],
        default="mock",
        help="Harness adapter to execute turns (default: mock)",
    )
    parser.add_argument("--model", default=None, help="Optional model override")
    parser.add_argument(
        "--mock-config",
        default=None,
        help="Optional JSON path with mock adapter rules",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=300,
        help="Timeout per turn in seconds (default: 300)",
    )
    parser.add_argument("--output", default=None, help="Optional output JSON file path")
    parser.add_argument(
        "--fail-on-fail",
        action="store_true",
        help="Exit with code 1 if any scenario fails",
    )
    args = parser.parse_args()

    skill_path = Path(args.skill_path)
    if not (skill_path / "SKILL.md").is_file():
        print(f"Error: SKILL.md not found at {skill_path}", file=sys.stderr)
        sys.exit(1)

    scenarios_path = Path(args.scenarios)
    if not scenarios_path.is_file():
        print(f"Error: Scenarios file not found: {scenarios_path}", file=sys.stderr)
        sys.exit(1)

    try:
        data = json.loads(scenarios_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Error reading scenarios file: {exc}", file=sys.stderr)
        sys.exit(1)

    parsed_name, _, _ = parse_skill_md(skill_path)
    if isinstance(data, dict):
        scenarios = data.get("scenarios", [])
        skill_name = str(data.get("skill_name") or parsed_name or skill_path.name)
    elif isinstance(data, list):
        scenarios = data
        skill_name = parsed_name or skill_path.name
    else:
        print("Error: scenarios JSON must be an object with 'scenarios' or a list", file=sys.stderr)
        sys.exit(1)

    adapter = get_adapter(args.harness, mock_rules=args.mock_config)
    probe = adapter.probe()
    if not probe.available or not probe.authenticated:
        print(
            f"Error: Harness '{args.harness}' is not ready: {probe.reason}",
            file=sys.stderr,
        )
        sys.exit(1)

    report = run_multiturn_eval(
        scenarios=scenarios,
        skill_path=skill_path,
        skill_name=skill_name,
        harness=args.harness,
        model=args.model,
        timeout=args.timeout,
        mock_config=args.mock_config,
        adapter=adapter,
    )

    serialized = json.dumps(report, indent=2)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(serialized + "\n", encoding="utf-8")

    print(serialized)
    if args.fail_on_fail and report["summary"]["failed_scenarios"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
