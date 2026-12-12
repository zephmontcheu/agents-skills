#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Improve a skill description based on eval results across agent harnesses."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.adapters import (  # noqa: E402
    ClaudeAdapter,
    HarnessAdapter,
    _tokenize_for_matching,
    get_adapter,
)
from scripts.utils import parse_skill_md  # noqa: E402


def _call_claude(prompt: str, model: str | None, timeout: int = 300) -> str:
    """Backward-compatible wrapper invoking ClaudeAdapter.run_prompt."""
    return ClaudeAdapter().run_prompt(prompt=prompt, model=model, timeout=timeout).response_text


def _deterministic_mock_refinement(
    skill_name: str,
    skill_content: str,
    current_description: str,
    failed_triggers: list[dict[str, Any]],
    false_triggers: list[dict[str, Any]],
    history: list[dict[str, Any]],
    iteration: int | None,
) -> str:
    """Generate a deterministic, non-repeating description refinement for mock mode."""
    seen_descriptions = {current_description.strip()}
    for h in history:
        if isinstance(h.get("description"), str):
            seen_descriptions.add(h["description"].strip())

    # Collect high-signal terms from failed positive queries and skill content,
    # excluding terms strongly associated with false triggers.
    false_tokens: set[str] = set()
    for r in false_triggers:
        false_tokens.update(_tokenize_for_matching(r.get("query", "")))

    candidate_terms: list[str] = []
    seen_terms: set[str] = set()
    current_tokens = _tokenize_for_matching(current_description)

    for r in failed_triggers:
        for tok in re.findall(r"[A-Za-z0-9_-]{3,}", r.get("query", "")):
            low = tok.lower()
            if low in false_tokens or low in current_tokens or low in seen_terms:
                continue
            if low in {"the", "and", "for", "with", "from", "into", "this", "that", "your"}:
                continue
            seen_terms.add(low)
            candidate_terms.append(tok.lower())

    if not candidate_terms:
        # Fall back to meaningful terms in skill body
        for tok in re.findall(r"[A-Za-z0-9_-]{4,}", skill_content):
            low = tok.lower()
            if low in false_tokens or low in current_tokens or low in seen_terms:
                continue
            if low in {"description", "name", "skill", "workflow", "markdown", "when", "user"}:
                continue
            seen_terms.add(low)
            candidate_terms.append(low)
            if len(candidate_terms) >= 8:
                break

    base = current_description.strip().rstrip(".")
    if not base.lower().startswith("use this skill"):
        base = f"Use this skill for {skill_name}: {base}"

    terms_slice = candidate_terms[:8]
    if terms_slice:
        addition = f" Trigger on tasks involving {', '.join(terms_slice)}."
    else:
        variant_idx = (iteration or len(history) + 1)
        addition = f" Focus specifically on {skill_name.replace('-', ' ')} requests (v{variant_idx})."

    candidate = (base + "." + addition).replace("..", ".")
    if candidate in seen_descriptions:
        candidate = f"{base}. Covers {', '.join(terms_slice) or skill_name} workflows (rev {(iteration or len(history)) + 1})."

    if len(candidate) > 1024:
        candidate = candidate[:1020].rsplit(" ", 1)[0].rstrip(",.") + "."
    return candidate


def _extract_new_description(text: str) -> str:
    match = re.search(r"<new_description>(.*?)</new_description>", text, re.DOTALL)
    return match.group(1).strip().strip('"') if match else text.strip().strip('"')


def improve_description(
    skill_name: str,
    skill_content: str,
    current_description: str,
    eval_results: dict[str, Any],
    history: list[dict[str, Any]],
    model: str | None = None,
    test_results: dict[str, Any] | None = None,
    log_dir: Path | None = None,
    iteration: int | None = None,
    harness: str = "claude",
    mock_config: Path | str | None = None,
    adapter: HarnessAdapter | None = None,
) -> str:
    """Call an agent harness adapter to improve the description based on eval results."""
    active_adapter = adapter or get_adapter(harness, mock_rules=mock_config)

    failed_triggers = [
        r for r in eval_results["results"]
        if r["should_trigger"] and not r["pass"]
    ]
    false_triggers = [
        r for r in eval_results["results"]
        if not r["should_trigger"] and not r["pass"]
    ]

    train_score = f"{eval_results['summary']['passed']}/{eval_results['summary']['total']}"
    if test_results:
        test_score = f"{test_results['summary']['passed']}/{test_results['summary']['total']}"
        scores_summary = f"Train: {train_score}, Test: {test_score}"
    else:
        scores_summary = f"Train: {train_score}"

    prompt = f"""You are optimizing a skill description for an agent skill called "{skill_name}". A "skill" uses progressive disclosure -- there is a title and description that the agent sees when deciding whether to use the skill, and then if it triggers the skill, it reads the SKILL.md file which has full instructions and links to helper resources.

The description appears in the agent's available skills list. When a user sends a query, the agent decides whether to invoke the skill based solely on the name and on this description. Your goal is to write a description that triggers for relevant queries, and doesn't trigger for irrelevant ones.

Here's the current description:
<current_description>
"{current_description}"
</current_description>

Current scores ({scores_summary}):
<scores_summary>
"""
    if failed_triggers:
        prompt += "FAILED TO TRIGGER (should have triggered but didn't):\n"
        for r in failed_triggers:
            prompt += f'  - "{r["query"]}" (triggered {r["triggers"]}/{r["runs"]} times)\n'
        prompt += "\n"

    if false_triggers:
        prompt += "FALSE TRIGGERS (triggered but shouldn't have):\n"
        for r in false_triggers:
            prompt += f'  - "{r["query"]}" (triggered {r["triggers"]}/{r["runs"]} times)\n'
        prompt += "\n"

    if history:
        prompt += "PREVIOUS ATTEMPTS (do NOT repeat these — try something structurally different):\n\n"
        for h in history:
            train_s = f"{h.get('train_passed', h.get('passed', 0))}/{h.get('train_total', h.get('total', 0))}"
            test_s = f"{h.get('test_passed', '?')}/{h.get('test_total', '?')}" if h.get("test_passed") is not None else None
            score_str = f"train={train_s}" + (f", test={test_s}" if test_s else "")
            prompt += f"<attempt {score_str}>\n"
            prompt += f'Description: "{h["description"]}"\n'
            if "results" in h:
                prompt += "Train results:\n"
                for r in h["results"]:
                    status = "PASS" if r["pass"] else "FAIL"
                    prompt += f'  [{status}] "{r["query"][:80]}" (triggered {r["triggers"]}/{r["runs"]})\n'
            if h.get("note"):
                prompt += f'Note: {h["note"]}\n'
            prompt += "</attempt>\n\n"

    prompt += f"""</scores_summary>

Skill content (for context on what the skill does):
<skill_content>
{skill_content}
</skill_content>

Based on the failures, write a new and improved description that is more likely to trigger correctly without overfitting to specific queries. Keep it concise (about 60-120 words), strictly under the 1024-character hard limit, and containing no '<' or '>' angle brackets.

Tips:
- Phrase in the imperative ("Use this skill for...") rather than passive summary.
- Focus on user intent and outcomes rather than internal implementation details.
- Make it distinctive relative to competing skills.

Please respond with only the new description text in <new_description> tags, nothing else."""

    if active_adapter.name == "mock":
        turn = active_adapter.run_prompt(prompt=prompt, model=model)
        raw_text = turn.response_text
        if not raw_text or raw_text.startswith("Mock response for:"):
            description = _deterministic_mock_refinement(
                skill_name=skill_name,
                skill_content=skill_content,
                current_description=current_description,
                failed_triggers=failed_triggers,
                false_triggers=false_triggers,
                history=history,
                iteration=iteration,
            )
            text = f"<new_description>{description}</new_description>"
        else:
            text = raw_text
            description = _extract_new_description(text)
    else:
        turn = active_adapter.run_prompt(prompt=prompt, model=model, disable_tools=True)
        text = turn.response_text
        description = _extract_new_description(text)

    transcript: dict[str, Any] = {
        "iteration": iteration,
        "harness": active_adapter.name,
        "prompt": prompt,
        "response": text,
        "parsed_description": description,
        "char_count": len(description),
        "over_limit": len(description) > 1024,
    }

    if len(description) > 1024:
        if active_adapter.name == "mock":
            shortened = description[:1020].rsplit(" ", 1)[0].rstrip(",.") + "."
            transcript["rewrite_description"] = shortened
            transcript["rewrite_char_count"] = len(shortened)
            description = shortened
        else:
            shorten_prompt = (
                f"{prompt}\n\n"
                f"---\n\n"
                f"A previous attempt produced this description, which at "
                f"{len(description)} characters is over the 1024-character hard limit:\n\n"
                f'"{description}"\n\n'
                f"Rewrite it to be under 1024 characters while keeping the most "
                f"important trigger words and intent coverage. Respond with only "
                f"the new description in <new_description> tags."
            )
            shorten_text = active_adapter.run_prompt(
                prompt=shorten_prompt, model=model, disable_tools=True
            ).response_text
            shortened = _extract_new_description(shorten_text)
            transcript["rewrite_prompt"] = shorten_prompt
            transcript["rewrite_response"] = shorten_text
            transcript["rewrite_description"] = shortened
            transcript["rewrite_char_count"] = len(shortened)
            description = shortened

    description = description.replace("<", "").replace(">", "").strip()
    if len(description) > 1024:
        description = description[:1023].rsplit(" ", 1)[0].rstrip(",;:") + "."

    transcript["final_description"] = description

    if log_dir:
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"improve_iter_{iteration or 'unknown'}.json"
        log_file.write_text(json.dumps(transcript, indent=2), encoding="utf-8")

    return description


def main() -> None:
    parser = argparse.ArgumentParser(description="Improve a skill description based on eval results")
    parser.add_argument("--eval-results", required=True, help="Path to eval results JSON (from run_eval.py)")
    parser.add_argument("--skill-path", required=True, help="Path to skill directory")
    parser.add_argument("--history", default=None, help="Path to history JSON (previous attempts)")
    parser.add_argument("--model", default=None, help="Model for improvement")
    parser.add_argument(
        "--harness",
        choices=["claude", "agy", "mock"],
        default="claude",
        help="Target harness adapter (default: claude)",
    )
    parser.add_argument(
        "--mock-config",
        default=None,
        help="Optional JSON path with mock adapter rules",
    )
    parser.add_argument("--verbose", action="store_true", help="Print thinking to stderr")
    args = parser.parse_args()

    skill_path = Path(args.skill_path)
    if not (skill_path / "SKILL.md").exists():
        print(f"Error: No SKILL.md found at {skill_path}", file=sys.stderr)
        sys.exit(1)

    adapter = get_adapter(args.harness, mock_rules=args.mock_config)
    probe = adapter.probe()
    if not probe.available or not probe.authenticated:
        print(
            f"Error: Harness '{args.harness}' is not ready: {probe.reason}",
            file=sys.stderr,
        )
        sys.exit(1)

    eval_results = json.loads(Path(args.eval_results).read_text(encoding="utf-8"))
    history = []
    if args.history:
        history = json.loads(Path(args.history).read_text(encoding="utf-8"))

    name, _, content = parse_skill_md(skill_path)
    current_description = eval_results["description"]

    if args.verbose:
        print(f"Current: {current_description}", file=sys.stderr)
        print(f"Score: {eval_results['summary']['passed']}/{eval_results['summary']['total']}", file=sys.stderr)

    new_description = improve_description(
        skill_name=name,
        skill_content=content,
        current_description=current_description,
        eval_results=eval_results,
        history=history,
        model=args.model,
        harness=args.harness,
        mock_config=args.mock_config,
        adapter=adapter,
    )

    if args.verbose:
        print(f"Improved: {new_description}", file=sys.stderr)

    output = {
        "description": new_description,
        "history": history + [
            {
                "description": current_description,
                "passed": eval_results["summary"]["passed"],
                "failed": eval_results["summary"]["failed"],
                "total": eval_results["summary"]["total"],
                "results": eval_results["results"],
            }
        ],
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
