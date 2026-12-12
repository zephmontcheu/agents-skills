#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""CI / non-regression gate combining validation, security, benchmark, routing, and multi-turn checks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.quick_validate import validate_skill_detailed  # noqa: E402
from scripts.security_audit import audit_skill  # noqa: E402

_EPS = 1e-9


def _load_json_dict(path_str: str, label: str) -> dict[str, Any]:
    path = Path(path_str)
    if not path.is_file():
        raise FileNotFoundError(f"{label} file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Corrupt or unreadable {label} JSON ({path}): {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{label} JSON must be an object ({path})")
    return data


def _extract_benchmark_metric(
    benchmark: dict[str, Any],
    config_name: str,
    metric_name: str,
) -> float | None:
    run_summary = benchmark.get("run_summary")
    if not isinstance(run_summary, dict):
        return None
    cfg = run_summary.get(config_name)
    if not isinstance(cfg, dict):
        return None
    metric = cfg.get(metric_name)
    if isinstance(metric, dict):
        val = metric.get("mean")
    else:
        val = metric
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    return float(val)


def evaluate_ci_gate(
    skill_path: Path,
    mode: str = "extended",
    benchmark_data: dict[str, Any] | None = None,
    baseline_benchmark_data: dict[str, Any] | None = None,
    routing_report_data: dict[str, Any] | None = None,
    multiturn_report_data: dict[str, Any] | None = None,
    mcp_report_data: dict[str, Any] | None = None,
    min_pass_rate: float = 0.8,
    max_regression: float = 0.05,
    min_routing_accuracy: float = 0.8,
    max_collision_rate: float | None = None,
    min_multiturn_rate: float = 0.8,
    max_token_increase_pct: float = 50.0,
    fail_on_security: str = "high",
    fail_on_warnings: bool = False,
) -> dict[str, Any]:
    """Run all enabled CI checks and return the structured CI gate report."""
    checks: list[dict[str, Any]] = []

    # 1. Skill validation
    val_res = validate_skill_detailed(skill_path, mode=mode)
    val_errors = val_res.get("errors", [])
    val_warnings = val_res.get("warnings", [])
    val_passed = bool(val_res.get("valid", False)) and (
        not fail_on_warnings or len(val_warnings) == 0
    )
    if not val_res.get("valid", False):
        val_details = f"Validation failed in {mode} mode: {'; '.join(val_errors)}"
    elif fail_on_warnings and val_warnings:
        val_details = f"Validation failed due to {len(val_warnings)} warning(s) (--fail-on-warnings): {'; '.join(val_warnings)}"
    else:
        val_details = f"Validation passed in {mode} mode ({len(val_warnings)} warning(s))"
    checks.append(
        {
            "name": "validation",
            "passed": val_passed,
            "mode": mode,
            "errors": val_errors,
            "warnings": val_warnings,
            "details": val_details,
        }
    )

    # 2. Security audit
    sec_res = audit_skill(skill_path, fail_on=fail_on_security)
    sec_passed = bool(sec_res.get("passed", False))
    sec_summary = sec_res.get("summary", {})
    sec_details = (
        f"Security audit passed (fail_on={fail_on_security}, risk_score={sec_res.get('risk_score', 0)}, "
        f"findings={sec_summary.get('total', 0)})"
        if sec_passed
        else f"Security audit failed (fail_on={fail_on_security}, risk_score={sec_res.get('risk_score', 0)}, "
        f"critical={sec_summary.get('critical', 0)}, high={sec_summary.get('high', 0)}, "
        f"medium={sec_summary.get('medium', 0)}, low={sec_summary.get('low', 0)})"
    )
    checks.append(
        {
            "name": "security_audit",
            "passed": sec_passed,
            "fail_on": fail_on_security,
            "risk_score": sec_res.get("risk_score", 0),
            "finding_summary": sec_summary,
            "details": sec_details,
        }
    )

    # 3. Benchmark checks
    if benchmark_data is not None:
        cand_pass = _extract_benchmark_metric(benchmark_data, "with_skill", "pass_rate")
        if cand_pass is None:
            raise ValueError(
                "Benchmark JSON missing numeric 'run_summary.with_skill.pass_rate.mean'"
            )

        min_rate_passed = cand_pass + _EPS >= min_pass_rate
        checks.append(
            {
                "name": "benchmark_min_pass_rate",
                "passed": min_rate_passed,
                "candidate": round(cand_pass, 4),
                "threshold": min_pass_rate,
                "details": (
                    f"Candidate pass rate {cand_pass:.4f} >= min_pass_rate {min_pass_rate:.4f}"
                    if min_rate_passed
                    else f"Candidate pass rate {cand_pass:.4f} < min_pass_rate {min_pass_rate:.4f}"
                ),
            }
        )

        # Compare against explicit baseline benchmark, or fallback to old_skill inside same benchmark
        base_pass: float | None = None
        base_tokens: float | None = None
        base_source = ""
        if baseline_benchmark_data is not None:
            base_pass = _extract_benchmark_metric(
                baseline_benchmark_data, "with_skill", "pass_rate"
            )
            if base_pass is None:
                raise ValueError(
                    "Baseline benchmark JSON missing numeric 'run_summary.with_skill.pass_rate.mean'"
                )
            base_tokens = _extract_benchmark_metric(
                baseline_benchmark_data, "with_skill", "tokens"
            )
            base_source = "baseline_benchmark"
        else:
            for fallback_cfg in ("old_skill", "without_skill"):
                alt_pass = _extract_benchmark_metric(benchmark_data, fallback_cfg, "pass_rate")
                if alt_pass is not None:
                    base_pass = alt_pass
                    base_tokens = _extract_benchmark_metric(
                        benchmark_data, fallback_cfg, "tokens"
                    )
                    base_source = fallback_cfg
                    break

        if base_pass is not None:
            delta = cand_pass - base_pass
            reg_passed = delta + _EPS >= -max_regression
            checks.append(
                {
                    "name": "benchmark_regression",
                    "passed": reg_passed,
                    "source": base_source,
                    "baseline": round(base_pass, 4),
                    "candidate": round(cand_pass, 4),
                    "delta": round(delta, 4),
                    "threshold": -max_regression,
                    "details": (
                        f"Pass rate delta {delta:+.4f} within max_regression {max_regression:.4f}"
                        if reg_passed
                        else f"Pass rate regressed by {-delta:.4f} (> max_regression {max_regression:.4f})"
                    ),
                }
            )

            cand_tokens = _extract_benchmark_metric(benchmark_data, "with_skill", "tokens")
            if cand_tokens is not None and base_tokens is not None and base_tokens > 0:
                tok_inc_pct = ((cand_tokens - base_tokens) / base_tokens) * 100.0
                tok_passed = tok_inc_pct <= max_token_increase_pct + _EPS
                checks.append(
                    {
                        "name": "benchmark_token_increase",
                        "passed": tok_passed,
                        "baseline_tokens": round(base_tokens, 2),
                        "candidate_tokens": round(cand_tokens, 2),
                        "increase_pct": round(tok_inc_pct, 2),
                        "threshold_pct": max_token_increase_pct,
                        "details": (
                            f"Token change {tok_inc_pct:+.2f}% <= max_token_increase_pct {max_token_increase_pct:.2f}%"
                            if tok_passed
                            else f"Token usage increased by {tok_inc_pct:.2f}% (> max_token_increase_pct {max_token_increase_pct:.2f}%)"
                        ),
                    }
                )

    # 4. Routing report check
    if routing_report_data is not None:
        r_summary = routing_report_data.get("summary")
        if not isinstance(r_summary, dict) or not isinstance(
            r_summary.get("accuracy"), (int, float)
        ) or isinstance(r_summary.get("accuracy"), bool):
            raise ValueError("Routing report JSON missing numeric 'summary.accuracy'")
        accuracy = float(r_summary["accuracy"])
        r_passed = accuracy + _EPS >= min_routing_accuracy
        checks.append(
            {
                "name": "routing_accuracy",
                "passed": r_passed,
                "accuracy": round(accuracy, 4),
                "threshold": min_routing_accuracy,
                "details": (
                    f"Routing accuracy {accuracy:.4f} >= min_routing_accuracy {min_routing_accuracy:.4f}"
                    if r_passed
                    else f"Routing accuracy {accuracy:.4f} < min_routing_accuracy {min_routing_accuracy:.4f}"
                ),
            }
        )
        if max_collision_rate is not None:
            raw_col = r_summary.get("collision_rate")
            if not isinstance(raw_col, (int, float)) or isinstance(raw_col, bool):
                raise ValueError("Routing report JSON missing numeric 'summary.collision_rate'")
            col_rate = float(raw_col)
            c_passed = col_rate <= max_collision_rate + _EPS
            checks.append(
                {
                    "name": "routing_collision_rate",
                    "passed": c_passed,
                    "collision_rate": round(col_rate, 4),
                    "threshold": max_collision_rate,
                    "details": (
                        f"Routing collision_rate {col_rate:.4f} <= max_collision_rate {max_collision_rate:.4f}"
                        if c_passed
                        else f"Routing collision_rate {col_rate:.4f} > max_collision_rate {max_collision_rate:.4f}"
                    ),
                }
            )

    # 5. Multi-turn report check
    if multiturn_report_data is not None:
        m_summary = multiturn_report_data.get("summary")
        if not isinstance(m_summary, dict) or not isinstance(
            m_summary.get("pass_rate"), (int, float)
        ) or isinstance(m_summary.get("pass_rate"), bool):
            raise ValueError("Multi-turn report JSON missing numeric 'summary.pass_rate'")
        pass_rate = float(m_summary["pass_rate"])
        m_passed = pass_rate + _EPS >= min_multiturn_rate
        checks.append(
            {
                "name": "multiturn_pass_rate",
                "passed": m_passed,
                "pass_rate": round(pass_rate, 4),
                "threshold": min_multiturn_rate,
                "details": (
                    f"Multi-turn pass_rate {pass_rate:.4f} >= min_multiturn_rate {min_multiturn_rate:.4f}"
                    if m_passed
                    else f"Multi-turn pass_rate {pass_rate:.4f} < min_multiturn_rate {min_multiturn_rate:.4f}"
                ),
            }
        )

    # 6. MCP report check
    if mcp_report_data is not None:
        proto = mcp_report_data.get("protocol_check") or {}
        static_chk = mcp_report_data.get("static_contract_check") or {}
        mcp_summary = mcp_report_data.get("summary") or {}
        proto_ok = bool(proto.get("passed", False))
        static_ok = bool(static_chk.get("passed", False))
        scen_failed = int(mcp_summary.get("failed", 0) or 0)
        mcp_ok = proto_ok and static_ok and scen_failed == 0
        checks.append(
            {
                "name": "mcp_harness",
                "passed": mcp_ok,
                "protocol_passed": proto_ok,
                "static_contract_passed": static_ok,
                "scenarios_failed": scen_failed,
                "details": (
                    "MCP protocol, static contract, and scenarios passed"
                    if mcp_ok
                    else f"MCP gate failed (protocol={proto_ok}, static={static_ok}, failed_scenarios={scen_failed})"
                ),
            }
        )

    total_checks = len(checks)
    passed_checks = sum(1 for c in checks if c["passed"])
    failed_checks = total_checks - passed_checks
    overall_passed = failed_checks == 0
    exit_code = 0 if overall_passed else 1

    return {
        "passed": overall_passed,
        "exit_code": exit_code,
        "checks": checks,
        "summary": {
            "total_checks": total_checks,
            "passed": passed_checks,
            "failed": failed_checks,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="CI non-regression gate for skill validation, security, benchmarks, routing, and multi-turn evals"
    )
    parser.add_argument("--skill-path", required=True, help="Path to candidate skill directory")
    parser.add_argument(
        "--mode",
        choices=["strict", "extended"],
        default="extended",
        help="Validation mode (default: extended)",
    )
    parser.add_argument("--benchmark", default=None, help="Path to candidate benchmark JSON")
    parser.add_argument(
        "--baseline-benchmark",
        default=None,
        help="Path to baseline benchmark JSON for regression comparison",
    )
    parser.add_argument("--routing-report", default=None, help="Path to routing eval JSON report")
    parser.add_argument(
        "--multiturn-report",
        default=None,
        help="Path to multi-turn eval JSON report",
    )
    parser.add_argument(
        "--mcp-report",
        default=None,
        help="Path to MCP test harness JSON report",
    )
    parser.add_argument(
        "--min-pass-rate",
        type=float,
        default=0.8,
        help="Minimum candidate benchmark pass rate (default: 0.8)",
    )
    parser.add_argument(
        "--max-regression",
        type=float,
        default=0.05,
        help="Maximum allowed pass rate drop vs baseline (default: 0.05)",
    )
    parser.add_argument(
        "--min-routing-accuracy",
        type=float,
        default=0.8,
        help="Minimum routing eval accuracy (default: 0.8)",
    )
    parser.add_argument(
        "--max-collision-rate",
        type=float,
        default=None,
        help="Optional maximum allowed routing collision rate (0.0-1.0)",
    )
    parser.add_argument(
        "--min-multiturn-rate",
        type=float,
        default=0.8,
        help="Minimum multi-turn pass rate (default: 0.8)",
    )
    parser.add_argument(
        "--max-token-increase-pct",
        type=float,
        default=50.0,
        help="Maximum allowed token usage increase percentage vs baseline (default: 50.0)",
    )
    parser.add_argument(
        "--fail-on-security",
        choices=["critical", "high", "medium", "low", "none"],
        default="high",
        help="Security audit failure threshold (default: high)",
    )
    parser.add_argument(
        "--fail-on-warnings",
        action="store_true",
        help="Fail validation check if any validation warnings are present",
    )
    parser.add_argument("--output", default=None, help="Optional output JSON report path")
    args = parser.parse_args()

    # Validate CLI args & thresholds (exit code 2 on invalid args / missing or corrupt files)
    skill_path = Path(args.skill_path)
    if not skill_path.is_dir():
        print(f"Error: Skill directory does not exist: {skill_path}", file=sys.stderr)
        sys.exit(2)

    for name, val in [
        ("--min-pass-rate", args.min_pass_rate),
        ("--min-routing-accuracy", args.min_routing_accuracy),
        ("--min-multiturn-rate", args.min_multiturn_rate),
    ]:
        if not (0.0 <= val <= 1.0):
            print(f"Error: {name} must be between 0.0 and 1.0 (got {val})", file=sys.stderr)
            sys.exit(2)

    if args.max_collision_rate is not None and not (0.0 <= args.max_collision_rate <= 1.0):
        print(
            f"Error: --max-collision-rate must be between 0.0 and 1.0 (got {args.max_collision_rate})",
            file=sys.stderr,
        )
        sys.exit(2)
    if args.max_regression < 0.0:
        print(f"Error: --max-regression must be >= 0.0 (got {args.max_regression})", file=sys.stderr)
        sys.exit(2)
    if args.max_token_increase_pct < 0.0:
        print(
            f"Error: --max-token-increase-pct must be >= 0.0 (got {args.max_token_increase_pct})",
            file=sys.stderr,
        )
        sys.exit(2)
    if args.baseline_benchmark and not args.benchmark:
        print("Error: --baseline-benchmark requires --benchmark", file=sys.stderr)
        sys.exit(2)

    try:
        benchmark_data = (
            _load_json_dict(args.benchmark, "benchmark") if args.benchmark else None
        )
        baseline_data = (
            _load_json_dict(args.baseline_benchmark, "baseline-benchmark")
            if args.baseline_benchmark
            else None
        )
        routing_data = (
            _load_json_dict(args.routing_report, "routing-report")
            if args.routing_report
            else None
        )
        multiturn_data = (
            _load_json_dict(args.multiturn_report, "multiturn-report")
            if args.multiturn_report
            else None
        )
        mcp_data = (
            _load_json_dict(args.mcp_report, "mcp-report")
            if args.mcp_report
            else None
        )

        report = evaluate_ci_gate(
            skill_path=skill_path,
            mode=args.mode,
            benchmark_data=benchmark_data,
            baseline_benchmark_data=baseline_data,
            routing_report_data=routing_data,
            multiturn_report_data=multiturn_data,
            mcp_report_data=mcp_data,
            min_pass_rate=args.min_pass_rate,
            max_regression=args.max_regression,
            min_routing_accuracy=args.min_routing_accuracy,
            max_collision_rate=args.max_collision_rate,
            min_multiturn_rate=args.min_multiturn_rate,
            max_token_increase_pct=args.max_token_increase_pct,
            fail_on_security=args.fail_on_security,
            fail_on_warnings=args.fail_on_warnings,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(2)

    serialized = json.dumps(report, indent=2)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(serialized + "\n", encoding="utf-8")

    print(serialized)
    sys.exit(report["exit_code"])


if __name__ == "__main__":
    main()
