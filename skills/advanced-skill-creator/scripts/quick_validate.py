#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Validate a skill directory against agentskills.io strict or runtime-extended rules."""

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

from scripts.utils import (  # noqa: E402
    extract_inline_commands,
    find_bundle_symlinks,
    iter_markdown_segments,
    load_frontmatter_and_body,
    parse_allowed_tools,
)

PORTABLE_PROPERTIES = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}

EXTENDED_PROPERTIES = {
    "context",
    "agent",
    "background",
    "paths",
    "disable-model-invocation",
    "user-invocable",
    "disable-slash-command",
    "disallowed-tools",
    "hooks",
    "model",
    "effort",
    "argument-hint",
}

ALLOWED_PROPERTIES = PORTABLE_PROPERTIES | EXTENDED_PROPERTIES

SUPPORTED_HOOK_EVENTS = {
    "PreToolUse",
    "PostToolUse",
    "PostToolUseFailure",
    "Stop",
    "SubagentStop",
    "UserPromptSubmit",
    "Notification",
    "PreCompact",
    "SessionStart",
    "SessionEnd",
    "PermissionRequest",
}
SUPPORTED_HOOK_TYPES = {"command", "http", "prompt", "agent"}
SUPPORTED_EFFORT_LEVELS = {"none", "low", "medium", "high", "xhigh", "max"}

OVERLY_BROAD_TOOL_TOKENS = {"Bash", "Bash(*)", "Bash(*:*)", "*", "mcp__*"}

_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_SNAKE_NAME_RE = re.compile(r"^[a-z0-9]+(_[a-z0-9]+)+$")
_NON_PORTABLE_VAR_RE = re.compile(
    r"(?:\$\{(?:CLAUDE_SKILL_DIR|CLAUDE_PLUGIN_ROOT|CLAUDE_SESSION_ID)\}|\$ARGUMENTS\b)"
)
_REL_REF_RE = re.compile(
    r"(?<![A-Za-z0-9_./-])((?:scripts|references|assets|agents)/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*)"
)
_RISKY_INLINE_CMD_RE = re.compile(
    r"(\bcurl\b[^|\n]*\|\s*(?:sh|bash)\b"
    r"|\bwget\b[^|\n]*\|\s*(?:sh|bash)\b"
    r"|\brm\s+-rf\b"
    r"|\beval\b"
    r"|\bmkfs\b"
    r"|\bdd\s+if=)",
    re.IGNORECASE,
)


def _has_unbalanced_brackets(glob_pattern: str) -> bool:
    depth = 0
    escaped = False
    for ch in glob_pattern:
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            if depth == 0:
                return True
            depth -= 1
    return depth != 0


def _has_comma_outside_parens(text: str) -> bool:
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            return True
    return False


def _is_broad_tool_token(token: str) -> bool:
    if token in OVERLY_BROAD_TOOL_TOKENS:
        return True
    if token.startswith("mcp__") and token.endswith("__*"):
        return True
    return False


def _validate_hooks(hooks: Any, add_diag) -> None:
    if not isinstance(hooks, dict):
        add_diag("INVALID_HOOKS", "error", "hooks", "Field 'hooks' must be a mapping", portable=False)
        return

    if not hooks:
        add_diag("INVALID_HOOKS", "error", "hooks", "Field 'hooks' must not be empty", portable=False)
        return

    for event_name, entries in hooks.items():
        if event_name not in SUPPORTED_HOOK_EVENTS:
            add_diag(
                "INVALID_HOOKS",
                "error",
                f"hooks.{event_name}",
                f"Unsupported hook event '{event_name}'. Allowed: {', '.join(sorted(SUPPORTED_HOOK_EVENTS))}",
                portable=False,
            )
            continue

        if not isinstance(entries, list) or not entries:
            add_diag(
                "INVALID_HOOKS",
                "error",
                f"hooks.{event_name}",
                f"Hook event '{event_name}' must map to a non-empty list of hook entries",
                portable=False,
            )
            continue

        for idx, entry in enumerate(entries):
            prefix = f"hooks.{event_name}[{idx}]"
            if not isinstance(entry, dict):
                add_diag("INVALID_HOOKS", "error", prefix, f"{prefix} must be a mapping", portable=False)
                continue

            unknown_entry_keys = set(entry.keys()) - {"matcher", "once", "hooks"}
            if unknown_entry_keys:
                add_diag(
                    "INVALID_HOOKS",
                    "error",
                    prefix,
                    f"Unexpected key(s) in {prefix}: {', '.join(sorted(unknown_entry_keys))}",
                    portable=False,
                )

            if "matcher" in entry:
                matcher = entry["matcher"]
                if not isinstance(matcher, str) or not matcher:
                    add_diag(
                        "INVALID_HOOKS",
                        "error",
                        f"{prefix}.matcher",
                        f"{prefix}.matcher must be a non-empty string",
                        portable=False,
                    )
                elif matcher != "*":
                    try:
                        re.compile(matcher)
                    except re.error as exc:
                        add_diag(
                            "INVALID_HOOKS",
                            "error",
                            f"{prefix}.matcher",
                            f"{prefix}.matcher is not a valid regex: {exc}",
                            portable=False,
                        )

            if "once" in entry and not isinstance(entry["once"], bool):
                add_diag(
                    "INVALID_HOOKS",
                    "error",
                    f"{prefix}.once",
                    f"{prefix}.once must be a boolean",
                    portable=False,
                )

            hook_items = entry.get("hooks")
            if not isinstance(hook_items, list) or not hook_items:
                add_diag(
                    "INVALID_HOOKS",
                    "error",
                    f"{prefix}.hooks",
                    f"{prefix}.hooks must be a non-empty list",
                    portable=False,
                )
                continue

            for h_idx, item in enumerate(hook_items):
                h_prefix = f"{prefix}.hooks[{h_idx}]"
                if not isinstance(item, dict):
                    add_diag("INVALID_HOOKS", "error", h_prefix, f"{h_prefix} must be a mapping", portable=False)
                    continue

                allowed_item_keys = {
                    "type",
                    "command",
                    "url",
                    "prompt",
                    "timeout",
                    "async",
                    "statusMessage",
                    "once",
                    "onFailure",
                    "if",
                    "shell",
                    "model",
                }
                unknown_item_keys = set(item.keys()) - allowed_item_keys
                if unknown_item_keys:
                    add_diag(
                        "INVALID_HOOKS",
                        "error",
                        h_prefix,
                        f"Unexpected key(s) in {h_prefix}: {', '.join(sorted(unknown_item_keys))}",
                        portable=False,
                    )

                htype = item.get("type")
                if not isinstance(htype, str) or htype not in SUPPORTED_HOOK_TYPES:
                    add_diag(
                        "INVALID_HOOKS",
                        "error",
                        f"{h_prefix}.type",
                        f"{h_prefix}.type must be one of: {', '.join(sorted(SUPPORTED_HOOK_TYPES))}",
                        portable=False,
                    )
                    continue

                if htype == "command":
                    cmd = item.get("command")
                    if not isinstance(cmd, str) or not cmd.strip():
                        add_diag(
                            "INVALID_HOOKS",
                            "error",
                            f"{h_prefix}.command",
                            f"{h_prefix}.command must be a non-empty string for type 'command'",
                            portable=False,
                        )
                elif htype == "http":
                    url = item.get("url")
                    if not isinstance(url, str) or not url.strip():
                        add_diag(
                            "INVALID_HOOKS",
                            "error",
                            f"{h_prefix}.url",
                            f"{h_prefix}.url must be a non-empty string for type 'http'",
                            portable=False,
                        )
                elif htype in {"prompt", "agent"}:
                    prompt = item.get("prompt")
                    if not isinstance(prompt, str) or not prompt.strip():
                        add_diag(
                            "INVALID_HOOKS",
                            "error",
                            f"{h_prefix}.prompt",
                            f"{h_prefix}.prompt must be a non-empty string for type '{htype}'",
                            portable=False,
                        )

                if "timeout" in item:
                    tval = item["timeout"]
                    if isinstance(tval, bool) or not isinstance(tval, (int, float)) or tval <= 0:
                        add_diag(
                            "INVALID_HOOKS",
                            "error",
                            f"{h_prefix}.timeout",
                            f"{h_prefix}.timeout must be a positive number",
                            portable=False,
                        )

                if "async" in item and not isinstance(item["async"], bool):
                    add_diag(
                        "INVALID_HOOKS",
                        "error",
                        f"{h_prefix}.async",
                        f"{h_prefix}.async must be a boolean",
                        portable=False,
                    )

                if "once" in item and not isinstance(item["once"], bool):
                    add_diag(
                        "INVALID_HOOKS",
                        "error",
                        f"{h_prefix}.once",
                        f"{h_prefix}.once must be a boolean",
                        portable=False,
                    )

                if "statusMessage" in item and not isinstance(item["statusMessage"], str):
                    add_diag(
                        "INVALID_HOOKS",
                        "error",
                        f"{h_prefix}.statusMessage",
                        f"{h_prefix}.statusMessage must be a string",
                        portable=False,
                    )


def validate_skill_detailed(skill_path: Path | str, mode: str = "extended") -> dict[str, Any]:
    """Validate a skill directory and return structured diagnostic results."""
    if mode not in {"strict", "extended"}:
        raise ValueError(f"Invalid validation mode: {mode!r} (expected 'strict' or 'extended')")

    skill_dir = Path(skill_path)
    resolved_dir = skill_dir.resolve()
    diagnostics: list[dict[str, Any]] = []
    runtime_extensions_used: list[str] = []
    portable_violations = False

    def add_diag(code: str, severity: str, field: str, message: str, *, portable: bool = True) -> None:
        nonlocal portable_violations
        if not portable:
            portable_violations = True
        diagnostics.append(
            {
                "code": code,
                "severity": severity,
                "field": field,
                "message": message,
                "portable": portable,
            }
        )

    skill_md = resolved_dir / "SKILL.md"
    if not skill_md.exists():
        add_diag("MISSING_SKILL_MD", "error", "SKILL.md", "SKILL.md not found", portable=False)
        return {
            "valid": False,
            "mode": mode,
            "skill_name": "",
            "skill_path": str(skill_dir),
            "portable": False,
            "runtime_extensions_used": [],
            "diagnostics": diagnostics,
            "errors": [d["message"] for d in diagnostics if d["severity"] == "error"],
            "warnings": [],
        }

    try:
        frontmatter, body, _ = load_frontmatter_and_body(resolved_dir)
    except (FileNotFoundError, ValueError) as exc:
        add_diag("INVALID_FRONTMATTER", "error", "frontmatter", str(exc), portable=False)
        return {
            "valid": False,
            "mode": mode,
            "skill_name": "",
            "skill_path": str(skill_dir),
            "portable": False,
            "runtime_extensions_used": [],
            "diagnostics": diagnostics,
            "errors": [d["message"] for d in diagnostics if d["severity"] == "error"],
            "warnings": [],
        }

    # Check frontmatter keys
    present_keys = set(frontmatter.keys())
    unexpected_keys = present_keys - ALLOWED_PROPERTIES
    if unexpected_keys:
        add_diag(
            "UNEXPECTED_FIELD",
            "error",
            ",".join(sorted(unexpected_keys)),
            (
                f"Unexpected key(s) in SKILL.md frontmatter: {', '.join(sorted(unexpected_keys))}. "
                f"Allowed properties are: {', '.join(sorted(ALLOWED_PROPERTIES))}"
            ),
            portable=False,
        )

    extended_present = sorted(present_keys & EXTENDED_PROPERTIES)
    runtime_extensions_used.extend(extended_present)

    if extended_present and mode == "strict":
        for ext_key in extended_present:
            add_diag(
                "EXTENDED_FIELD_IN_STRICT_MODE",
                "error",
                ext_key,
                f"Field '{ext_key}' is a runtime extension not supported in strict agentskills.io mode",
                portable=False,
            )

    # Required: name
    skill_name = ""
    if "name" not in frontmatter:
        add_diag("MISSING_NAME", "error", "name", "Missing 'name' in frontmatter", portable=False)
    else:
        raw_name = frontmatter.get("name")
        if not isinstance(raw_name, str):
            add_diag(
                "INVALID_NAME",
                "error",
                "name",
                f"Name must be a string, got {type(raw_name).__name__}",
                portable=False,
            )
        else:
            skill_name = raw_name.strip()
            if not skill_name:
                add_diag("INVALID_NAME", "error", "name", "Name must be non-empty", portable=False)
            else:
                if len(skill_name) > 64:
                    add_diag(
                        "INVALID_NAME",
                        "error",
                        "name",
                        f"Name is too long ({len(skill_name)} characters). Maximum is 64 characters.",
                        portable=False,
                    )
                if not _NAME_RE.match(skill_name):
                    if mode == "extended" and _SNAKE_NAME_RE.match(skill_name):
                        add_diag(
                            "NON_PORTABLE_NAME",
                            "warning",
                            "name",
                            f"Snake-case name '{skill_name}' is non-portable under agentskills.io (requires kebab-case)",
                            portable=False,
                        )
                    else:
                        add_diag(
                            "INVALID_NAME",
                            "error",
                            "name",
                            f"Name '{skill_name}' must match ^[a-z0-9]+(-[a-z0-9]+)*$ (kebab-case without leading/trailing/consecutive hyphens)",
                            portable=False,
                        )
                dir_name = resolved_dir.name
                if dir_name and skill_name != dir_name:
                    severity = "error" if mode == "strict" else "warning"
                    add_diag(
                        "NAME_DIRECTORY_MISMATCH",
                        severity,
                        "name",
                        f"Skill name '{skill_name}' does not match directory name '{dir_name}'",
                        portable=False,
                    )

    # Required: description
    if "description" not in frontmatter:
        add_diag("MISSING_DESCRIPTION", "error", "description", "Missing 'description' in frontmatter", portable=False)
    else:
        raw_desc = frontmatter.get("description")
        if not isinstance(raw_desc, str):
            add_diag(
                "INVALID_DESCRIPTION",
                "error",
                "description",
                f"Description must be a string, got {type(raw_desc).__name__}",
                portable=False,
            )
        else:
            desc = raw_desc.strip()
            if not desc:
                add_diag(
                    "INVALID_DESCRIPTION",
                    "error",
                    "description",
                    "Description must be non-empty",
                    portable=False,
                )
            else:
                if "<" in desc or ">" in desc:
                    add_diag(
                        "INVALID_DESCRIPTION",
                        "error",
                        "description",
                        "Description cannot contain angle brackets (< or >)",
                        portable=False,
                    )
                if len(desc) > 1024:
                    add_diag(
                        "INVALID_DESCRIPTION",
                        "error",
                        "description",
                        f"Description is too long ({len(desc)} characters). Maximum is 1024 characters.",
                        portable=False,
                    )

    # Optional portable: license
    if "license" in frontmatter:
        lic = frontmatter["license"]
        if not isinstance(lic, str) or not lic.strip():
            add_diag("INVALID_LICENSE", "error", "license", "Field 'license' must be a non-empty string", portable=False)

    # Optional portable: compatibility
    if "compatibility" in frontmatter and frontmatter["compatibility"] is not None:
        comp = frontmatter["compatibility"]
        if not isinstance(comp, str):
            add_diag(
                "INVALID_COMPATIBILITY",
                "error",
                "compatibility",
                f"Compatibility must be a string, got {type(comp).__name__}",
                portable=False,
            )
        elif len(comp) > 500:
            add_diag(
                "INVALID_COMPATIBILITY",
                "error",
                "compatibility",
                f"Compatibility is too long ({len(comp)} characters). Maximum is 500 characters.",
                portable=False,
            )

    # Optional portable: metadata
    if "metadata" in frontmatter and frontmatter["metadata"] is not None:
        meta = frontmatter["metadata"]
        if not isinstance(meta, dict):
            add_diag("INVALID_METADATA", "error", "metadata", "Field 'metadata' must be a YAML mapping", portable=False)
        else:
            for k, v in meta.items():
                if not isinstance(k, str):
                    add_diag(
                        "INVALID_METADATA",
                        "error",
                        "metadata",
                        f"Metadata key {k!r} must be a string",
                        portable=False,
                    )
                if mode == "strict" and not isinstance(v, str):
                    add_diag(
                        "INVALID_METADATA",
                        "error",
                        f"metadata.{k}",
                        f"In strict agentskills.io mode, metadata value for '{k}' must be a string (got {type(v).__name__})",
                        portable=False,
                    )

    # Optional portable (experimental): allowed-tools
    has_allowed_tools = False
    if "allowed-tools" in frontmatter and frontmatter["allowed-tools"] is not None:
        raw_tools = frontmatter["allowed-tools"]
        if mode == "strict":
            if not isinstance(raw_tools, str) or not raw_tools.strip():
                add_diag(
                    "NON_PORTABLE_ALLOWED_TOOLS",
                    "error",
                    "allowed-tools",
                    "In strict agentskills.io mode, 'allowed-tools' must be a non-empty space-delimited string",
                    portable=False,
                )
            elif _has_comma_outside_parens(raw_tools):
                add_diag(
                    "NON_PORTABLE_ALLOWED_TOOLS",
                    "error",
                    "allowed-tools",
                    "In strict agentskills.io mode, 'allowed-tools' must be space-delimited (not comma-separated)",
                    portable=False,
                )
        else:
            if isinstance(raw_tools, str):
                if not raw_tools.strip():
                    add_diag(
                        "INVALID_ALLOWED_TOOLS",
                        "error",
                        "allowed-tools",
                        "Field 'allowed-tools' must not be empty",
                        portable=False,
                    )
            elif isinstance(raw_tools, list):
                if not raw_tools or any(not isinstance(item, str) or not item.strip() for item in raw_tools):
                    add_diag(
                        "INVALID_ALLOWED_TOOLS",
                        "error",
                        "allowed-tools",
                        "Field 'allowed-tools' list must contain only non-empty strings",
                        portable=False,
                    )
            else:
                add_diag(
                    "INVALID_ALLOWED_TOOLS",
                    "error",
                    "allowed-tools",
                    "Field 'allowed-tools' must be a string or list of strings",
                    portable=False,
                )

        if isinstance(raw_tools, list) or (
            isinstance(raw_tools, str) and _has_comma_outside_parens(raw_tools)
        ):
            portable_violations = True

        tokens = parse_allowed_tools(raw_tools)
        has_allowed_tools = len(tokens) > 0
        broad_tokens = [tok for tok in tokens if _is_broad_tool_token(tok)]
        if broad_tokens:
            add_diag(
                "OVERLY_BROAD_ALLOWED_TOOLS",
                "warning",
                "allowed-tools",
                f"Overly broad allowed-tools pattern(s): {', '.join(broad_tokens)}. Scope tools using least privilege (e.g., 'Bash(git *)').",
                portable=True,
            )

    # Extended runtime fields validation (validate schema even in strict mode so issues are surfaced)
    context_val = frontmatter.get("context")
    if "context" in frontmatter:
        if context_val != "fork":
            add_diag(
                "INVALID_CONTEXT",
                "error",
                "context",
                f"Field 'context' must be 'fork', got {context_val!r}",
                portable=False,
            )

    if "agent" in frontmatter:
        agent_val = frontmatter["agent"]
        if not isinstance(agent_val, str) or not agent_val.strip():
            add_diag("INVALID_AGENT", "error", "agent", "Field 'agent' must be a non-empty string", portable=False)
        elif context_val != "fork":
            add_diag(
                "AGENT_WITHOUT_FORK",
                "warning",
                "agent",
                "Field 'agent' has no effect unless 'context: fork' is also set",
                portable=False,
            )

    if "background" in frontmatter:
        bg_val = frontmatter["background"]
        if not isinstance(bg_val, bool):
            add_diag(
                "INVALID_BACKGROUND",
                "error",
                "background",
                f"Field 'background' must be a native YAML boolean (true/false), got {type(bg_val).__name__}",
                portable=False,
            )
        elif context_val != "fork":
            add_diag(
                "BACKGROUND_WITHOUT_FORK",
                "warning",
                "background",
                "Field 'background' typically requires 'context: fork'",
                portable=False,
            )

    if "paths" in frontmatter:
        paths_val = frontmatter["paths"]
        globs: list[str] = []
        paths_ok = True
        if isinstance(paths_val, str):
            if not paths_val.strip():
                paths_ok = False
            else:
                globs = [p.strip() for p in paths_val.split(",")]
                if any(not g for g in globs):
                    paths_ok = False
        elif isinstance(paths_val, list):
            if not paths_val or any(not isinstance(p, str) or not p.strip() for p in paths_val):
                paths_ok = False
            else:
                globs = [p.strip() for p in paths_val]
        else:
            paths_ok = False

        if not paths_ok:
            add_diag(
                "INVALID_PATHS",
                "error",
                "paths",
                "Field 'paths' must be a non-empty glob string (comma-separated) or non-empty list of glob strings",
                portable=False,
            )
        else:
            for g in globs:
                if "\x00" in g or _has_unbalanced_brackets(g):
                    add_diag(
                        "INVALID_PATHS",
                        "error",
                        "paths",
                        f"Invalid glob pattern in 'paths': {g!r}",
                        portable=False,
                    )

    dmi_val = frontmatter.get("disable-model-invocation")
    if "disable-model-invocation" in frontmatter and not isinstance(dmi_val, bool):
        add_diag(
            "INVALID_DISABLE_MODEL_INVOCATION",
            "error",
            "disable-model-invocation",
            f"Field 'disable-model-invocation' must be a native YAML boolean, got {type(dmi_val).__name__}",
            portable=False,
        )

    ui_val = frontmatter.get("user-invocable")
    if "user-invocable" in frontmatter and not isinstance(ui_val, bool):
        add_diag(
            "INVALID_USER_INVOCABLE",
            "error",
            "user-invocable",
            f"Field 'user-invocable' must be a native YAML boolean, got {type(ui_val).__name__}",
            portable=False,
        )

    if dmi_val is True and ui_val is False:
        add_diag(
            "UNREACHABLE_SKILL",
            "error",
            "disable-model-invocation",
            "Both 'disable-model-invocation: true' and 'user-invocable: false' are set; the skill cannot be invoked by users or the model",
            portable=False,
        )

    if "disable-slash-command" in frontmatter and not isinstance(
        frontmatter["disable-slash-command"], bool
    ):
        add_diag(
            "INVALID_DISABLE_SLASH_COMMAND",
            "error",
            "disable-slash-command",
            f"Field 'disable-slash-command' must be a native YAML boolean, got {type(frontmatter['disable-slash-command']).__name__}",
            portable=False,
        )

    if "disallowed-tools" in frontmatter and frontmatter["disallowed-tools"] is not None:
        dis_tools = frontmatter["disallowed-tools"]
        if isinstance(dis_tools, str):
            if not dis_tools.strip():
                add_diag(
                    "INVALID_DISALLOWED_TOOLS",
                    "error",
                    "disallowed-tools",
                    "Field 'disallowed-tools' must not be empty",
                    portable=False,
                )
        elif isinstance(dis_tools, list):
            if not dis_tools or any(not isinstance(item, str) or not item.strip() for item in dis_tools):
                add_diag(
                    "INVALID_DISALLOWED_TOOLS",
                    "error",
                    "disallowed-tools",
                    "Field 'disallowed-tools' list must contain only non-empty strings",
                    portable=False,
                )
        else:
            add_diag(
                "INVALID_DISALLOWED_TOOLS",
                "error",
                "disallowed-tools",
                "Field 'disallowed-tools' must be a string or list of strings",
                portable=False,
            )

    if "hooks" in frontmatter:
        _validate_hooks(frontmatter["hooks"], add_diag)

    if "model" in frontmatter:
        m_val = frontmatter["model"]
        if not isinstance(m_val, str) or not m_val.strip():
            add_diag("INVALID_MODEL", "error", "model", "Field 'model' must be a non-empty string", portable=False)

    if "effort" in frontmatter:
        e_val = frontmatter["effort"]
        if not isinstance(e_val, str) or e_val not in SUPPORTED_EFFORT_LEVELS:
            add_diag(
                "INVALID_EFFORT",
                "error",
                "effort",
                f"Field 'effort' must be one of: {', '.join(sorted(SUPPORTED_EFFORT_LEVELS))}",
                portable=False,
            )

    if "argument-hint" in frontmatter:
        ah_val = frontmatter["argument-hint"]
        if not isinstance(ah_val, str):
            add_diag(
                "INVALID_ARGUMENT_HINT",
                "error",
                "argument-hint",
                "Field 'argument-hint' must be a string",
                portable=False,
            )

    # Dynamic context injection !`command` checks
    inline_cmds = extract_inline_commands(body)
    if inline_cmds:
        if "inline_commands" not in runtime_extensions_used:
            runtime_extensions_used.append("inline_commands")
        if mode == "strict":
            add_diag(
                "INLINE_COMMAND_IN_STRICT_MODE",
                "error",
                "body",
                f"Found {len(inline_cmds)} live dynamic injection (!`cmd`) expression(s), which are not portable in strict agentskills.io mode",
                portable=False,
            )
        else:
            for cmd in inline_cmds:
                if not cmd.strip():
                    add_diag(
                        "EMPTY_INLINE_COMMAND",
                        "error",
                        "body",
                        "Empty dynamic context injection (!``) found in SKILL.md body",
                        portable=False,
                    )
                elif _RISKY_INLINE_CMD_RE.search(cmd):
                    add_diag(
                        "RISKY_INLINE_COMMAND",
                        "warning",
                        "body",
                        f"Potentially risky dynamic inline command: {cmd!r}",
                        portable=False,
                    )
            if not has_allowed_tools:
                add_diag(
                    "INLINE_COMMAND_UNSCOPED",
                    "warning",
                    "allowed-tools",
                    "Skill uses live !`cmd` dynamic injection without scoping 'allowed-tools'",
                    portable=False,
                )

    # Structural & portability body checks
    try:
        full_text = skill_md.read_text(encoding="utf-8")
    except OSError:
        full_text = ""

    if not body.strip():
        add_diag("EMPTY_BODY", "warning", "body", "SKILL.md Markdown body is empty", portable=True)

    total_lines = len(full_text.splitlines())
    if total_lines > 500:
        add_diag(
            "BODY_TOO_LONG",
            "warning",
            "body",
            f"SKILL.md is {total_lines} lines (> 500 recommended); move details into references/",
            portable=True,
        )

    for sym_path, sym_reason in find_bundle_symlinks(resolved_dir):
        if "escapes" in sym_reason or "Broken" in sym_reason:
            add_diag(
                "EXTERNAL_SYMLINK",
                "error",
                "bundle",
                f"External or broken symlink in skill bundle ({sym_path.relative_to(resolved_dir)}): {sym_reason}",
                portable=False,
            )

    # Check non-portable runtime template variables & broken relative references outside fenced blocks
    body_segments = iter_markdown_segments(body)
    for seg in body_segments:
        if seg["kind"] == "fenced":
            continue
        seg_text = seg["text"]
        if mode == "strict":
            m_var = _NON_PORTABLE_VAR_RE.search(seg_text)
            if m_var:
                add_diag(
                    "NON_PORTABLE_RUNTIME_VAR",
                    "error",
                    "body",
                    f"Runtime-specific variable {m_var.group(0)!r} is not portable in strict agentskills.io mode",
                    portable=False,
                )
        for m_ref in _REL_REF_RE.finditer(seg_text):
            rel_ref = m_ref.group(1).rstrip(".,;:)")
            if any(ch in rel_ref for ch in ("<", ">", "*", "{", "}", "...")):
                continue
            target_ref = resolved_dir / rel_ref
            if not target_ref.exists():
                add_diag(
                    "BROKEN_RELATIVE_REF",
                    "warning",
                    "body",
                    f"Referenced bundle path '{rel_ref}' does not exist in skill directory",
                    portable=True,
                )

    errors = [d["message"] for d in diagnostics if d["severity"] == "error"]
    warnings = [d["message"] for d in diagnostics if d["severity"] == "warning"]
    valid = len(errors) == 0
    portable = (
        valid
        and not portable_violations
        and len(runtime_extensions_used) == 0
    )

    return {
        "valid": valid,
        "mode": mode,
        "skill_name": skill_name,
        "skill_path": str(skill_dir),
        "portable": portable,
        "runtime_extensions_used": runtime_extensions_used,
        "diagnostics": diagnostics,
        "errors": errors,
        "warnings": warnings,
    }


def validate_skill(skill_path: Path | str, mode: str = "extended") -> tuple[bool, str]:
    """Validate a skill directory, returning (valid, message)."""
    result = validate_skill_detailed(skill_path, mode=mode)
    if result["valid"]:
        if result["warnings"]:
            return True, f"Skill is valid! ({len(result['warnings'])} warning(s): {'; '.join(result['warnings'])})"
        return True, "Skill is valid!"
    return False, "; ".join(result["errors"])


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate a skill directory against agentskills.io or extended runtime rules"
    )
    parser.add_argument("skill_directory", help="Path to the skill directory")
    parser.add_argument(
        "--mode",
        choices=["strict", "extended"],
        default="extended",
        help="Validation mode: 'extended' (default) or 'strict' (agentskills.io portable)",
    )
    parser.add_argument(
        "--strict-portable",
        action="store_true",
        help="Alias for --mode strict",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output structured JSON diagnostics",
    )
    args = parser.parse_args()

    mode = "strict" if args.strict_portable else args.mode
    result = validate_skill_detailed(args.skill_directory, mode=mode)

    if args.as_json:
        print(json.dumps(result, indent=2))
    else:
        if result["valid"]:
            print("Skill is valid!")
            for w in result["warnings"]:
                print(f"WARNING: {w}", file=sys.stderr)
        else:
            for err in result["errors"]:
                print(f"ERROR: {err}")
            for w in result["warnings"]:
                print(f"WARNING: {w}", file=sys.stderr)

    sys.exit(0 if result["valid"] else 1)


if __name__ == "__main__":
    main()
