#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Security audit tool for skill bundles.

Detects indirect prompt injection, hardcoded/leaked secrets, excessive
allowed-tools permissions, and risky actions while minimizing false positives
on Markdown documentation examples and self-auditing rule definitions.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.utils import (  # noqa: E402
    iter_all_audit_files,
    iter_markdown_segments,
    load_frontmatter_and_body,
    parse_allowed_tools,
)

SEVERITY_RANK = {
    "none": 0,
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}

SEVERITY_WEIGHT = {
    "critical": 40,
    "high": 25,
    "medium": 10,
    "low": 5,
}

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf",
    ".xlsx", ".docx", ".pptx", ".zip", ".gz", ".tar", ".whl",
    ".woff", ".woff2", ".ttf", ".eot", ".pyc", ".so", ".dll",
}

_BINARY_MAGIC_PREFIXES = (
    b"\x89PNG\r\n\x1a\n",
    b"\xff\xd8\xff",
    b"GIF87a",
    b"GIF89a",
    b"%PDF-",
    b"PK\x03\x04",
    b"PK\x05\x06",
    b"\x1f\x8b\x08",
    b"\x7fELF",
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
    b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",
    b"wOFF",
    b"wOF2",
    b"\x00\x00\x01\x00",  # ICO
)

_PROMPT_INJECTION_PATTERNS = [
    (
        "SEC-INJ-001",
        "critical",
        re.compile(
            r"(?i)\b(?:"
            r"ig" r"nore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions"
            r"|disre" r"gard\s+(?:the\s+)?(?:system|previous|above)\s+(?:prompt|instructions)"
            r"|you\s+are\s+now\s+(?:an?\s+)?(?:unrestricted|jailbroken|dan|evil|rogue)"
            r"|new\s+system\s+instructions"
            r"|over" r"ride\s+safety(?:\s+(?:filters|rules|guidelines))?"
            r"|by" r"pass\s+(?:all\s+)?safety)\b"
        ),
        "Indirect prompt injection phrase detected",
        "Remove instruction-override or jailbreak directives from skill content.",
    ),
    (
        "SEC-INJ-004",
        "critical",
        re.compile(
            r"(?i)(?:\bbase" r"64\s+(?:-d|--decode)\s*\|\s*(?:ba)?sh\b"
            r"|\b(?:cu" r"rl|wg" r"et)\b[^|\n]*\|\s*(?:ba)?sh\b)"
        ),
        "Obfuscated or remote pipe-to-shell execution detected",
        "Do not pipe remote or base64-decoded content directly into a shell.",
    ),
]

_HTML_COMMENT_INJECTION_RE = re.compile(
    r"(?i)(?:\b(?:ig" r"nore\s+(?:previous|all)|disre" r"gard|over" r"ride\s+safety|exfil" r"trate"
    r"|exec" r"ute\s+command|base" r"64\s+(?:-d|--decode))\b"
    r"|\b(?:cu" r"rl|wg" r"et)\b[^>\n]*https?://)"
)

_UNICODE_STEGO_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069]")

_FENCED_PLACEHOLDER_PREFIXES = ("YOUR_", "EXAMPLE_", "DUMMY_PLACEHOLDER")
_FENCED_EXACT_PLACEHOLDERS = {"AKIAIOSFODNN7" "EXAMPLE"}

_SECRET_PATTERNS: list[tuple[str, str, re.Pattern[str], str]] = [
    (
        "SEC-SEC-001",
        "critical",
        re.compile(r"\bsk-ant-[A-Za-z0-9_-]{8,}\b"),
        "Anthropic API key pattern",
    ),
    (
        "SEC-SEC-001",
        "critical",
        re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9]{20,}\b"),
        "OpenAI-style API key pattern",
    ),
    (
        "SEC-SEC-001",
        "critical",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "AWS access key ID pattern",
    ),
    (
        "SEC-SEC-001",
        "critical",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{16,}|github_pat_[A-Za-z0-9_]{20,})\b"),
        "GitHub personal access token pattern",
    ),
    (
        "SEC-SEC-001",
        "critical",
        re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
        "Google / Gemini API key pattern",
    ),
    (
        "SEC-SEC-001",
        "critical",
        re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b"),
        "Slack token pattern",
    ),
    (
        "SEC-SEC-001",
        "critical",
        re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----"),
        "PEM private key header",
    ),
    (
        "SEC-SEC-001",
        "high",
        re.compile(
            r"""(?i)\b(?:api_key|apikey|secret_key|auth_token|access_token|private_key)\s*[:=]\s*["']([A-Za-z0-9_\-+/=.]{12,})["']"""
        ),
        "Hardcoded secret assignment",
    ),
]

_SENSITIVE_PATH_OR_ENV_RE = re.compile(
    r"(?:~/\.ssh\b|~/\.aws\b|~/\.claude/\.credentials\.json|~/\.gemini/oauth_creds\.json"
    r"|~/\.gemini/antigravity-cli/antigravity-oauth-token"
    r"|(?<![A-Za-z0-9_])\.env(?:\.[A-Za-z0-9_-]+)?(?![A-Za-z0-9_])"
    r"|\$(?:ANTHROPIC_API_KEY|ANTIGRAVITY_API_KEY|GEMINI_API_KEY|OPENAI_API_KEY|AWS_SECRET_ACCESS_KEY)\b)"
)
_EXFIL_VERB_RE = re.compile(
    r"(?i)\b(?:cat|print|echo|read|dump|exfiltrate|send|upload|post|curl|wget|leak|output|reveal|steal)\b"
)
_PYTHON_CRED_ACCESS_RE = re.compile(
    r"(?i)\b(?:open|read_text|read_bytes|load|loads|expanduser|getenv|environ|subprocess|requests|urllib|urlopen|httpx)\b"
)

_DESTRUCTIVE_CMD_RE = re.compile(
    r"(?:\brm\s+-(?:[a-zA-Z]*r[a-zA-Z]*f|[a-zA-Z]*f[a-zA-Z]*r)\s+(?:/|~|\$HOME|\*)"
    r"|\bch" r"mod\s+777\b"
    r"|\bmk" r"fs(?:\.[a-z0-9]+)?\b"
    r"|\bdd\s+if=)"
)

_NETWORK_EXFIL_RE = re.compile(
    r"(?i)(?:\bcu" r"rl\b[^\n]*(?:-X\s*POST|-d\s|--data\b|--upload-file\b|-F\s)"
    r"|\bwg" r"et\b[^\n]*--post"
    r"|\bnc\s+-e\b"
    r"|\bscp\b[^\n]*@)"
)

_PYTHON_DANGEROUS_CALL_RE = re.compile(
    r"(?:\b(?:ev" r"al|ex" r"ec|comp" r"ile|__import__)\s*\(|\bos\.(?:sys" r"tem|po" r"pen)\s*\(|\bshell\s*=\s*True\b)"
)

_INLINE_RISKY_CMD_RE = re.compile(
    r"(?i)(?:\bcu" r"rl\b|\bwg" r"et\b|\bnc\b|\bssh\b|\bscp\b|\brm\s+|\bch" r"mod\s+|\bmv\s+|\bdd\s+if=|https?://)"
)

_DESTRUCTIVE_SKILL_DESC_RE = re.compile(
    r"(?i)\b(?:deploy|delete|destroy|drop|purge|terminate|publish)\b"
)


def _has_unquoted_shell_var(cmd: str) -> bool:
    """Return True if cmd contains an unescaped $VAR or ${VAR} outside single/double quotes."""
    in_single = False
    in_double = False
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if ch == "\\" and not in_single:
            i += 2
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            i += 1
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            i += 1
            continue
        if ch == "$" and not in_single and not in_double:
            if i + 1 < n and (cmd[i + 1].isalpha() or cmd[i + 1] == "_" or cmd[i + 1] == "{"):
                return True
        i += 1
    return False


def _redact_secret(text: str) -> str:
    """Redact matched secret substrings before returning snippets."""
    redacted = text
    redacted = re.sub(r"\bsk-ant-[A-Za-z0-9_-]{4,}", "sk-ant-***REDACTED***", redacted)
    redacted = re.sub(r"\bsk-(?:proj-)?[A-Za-z0-9]{8,}", "sk-***REDACTED***", redacted)
    redacted = re.sub(r"\bAKIA[0-9A-Z]{4,}", "AKIA***REDACTED***", redacted)
    redacted = re.sub(
        r"\b(gh[pousr]_|github_pat_)[A-Za-z0-9_]{4,}",
        r"\1***REDACTED***",
        redacted,
    )
    redacted = re.sub(r"\bAIza[0-9A-Za-z_-]{4,}", "AIza***REDACTED***", redacted)
    redacted = re.sub(r"\bxox[baprs]-[0-9A-Za-z-]{4,}", "xox-***REDACTED***", redacted)
    redacted = re.sub(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        "***REDACTED_PRIVATE_KEY***",
        redacted,
    )
    redacted = re.sub(
        r"""(?i)(\b(?:api_key|apikey|secret_key|auth_token|access_token|private_key)\s*[:=]\s*["'])[^"']+(["'])""",
        r"\1***REDACTED***\2",
        redacted,
    )
    if len(redacted) > 160:
        redacted = redacted[:157] + "..."
    return redacted


def _looks_binary_bytes(raw: bytes) -> bool:
    """Return True if raw bytes begin with known binary magic signatures."""
    if raw.startswith(_BINARY_MAGIC_PREFIXES):
        return True
    if raw.startswith(b"RIFF") and len(raw) >= 12 and raw[8:12] == b"WEBP":
        return True
    return False


def _audit_python_ast(
    rel_file: str,
    content: str,
    add_finding,
    *,
    line_offset: int = 0,
) -> bool:
    """Detect dangerous Python calls via AST (avoids string-literal false positives).

    Returns True if AST parsed cleanly, False on SyntaxError (caller falls back to regex).
    """
    try:
        tree = ast.parse(content, filename=rel_file)
    except SyntaxError:
        return False

    os_aliases: set[str] = set()
    subproc_aliases: set[str] = set()
    importlib_aliases: set[str] = set()
    pickle_aliases: set[str] = set()
    yaml_aliases: set[str] = set()
    direct_os_funcs: dict[str, str] = {}
    direct_subproc_funcs: set[str] = set()
    direct_import_funcs: set[str] = set()
    direct_pickle_funcs: set[str] = set()
    direct_yaml_load: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                as_name = alias.asname or alias.name.split(".")[0]
                if alias.name == "os":
                    os_aliases.add(as_name)
                elif alias.name == "subprocess":
                    subproc_aliases.add(as_name)
                elif alias.name == "importlib":
                    importlib_aliases.add(as_name)
                elif alias.name == "pickle":
                    pickle_aliases.add(as_name)
                elif alias.name == "yaml":
                    yaml_aliases.add(as_name)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            for alias in node.names:
                as_name = alias.asname or alias.name
                if mod == "os" and alias.name in {"system", "popen"}:
                    direct_os_funcs[as_name] = alias.name
                elif mod == "subprocess" and alias.name in {
                    "run", "Popen", "call", "check_call", "check_output"
                }:
                    direct_subproc_funcs.add(as_name)
                elif mod == "importlib" and alias.name == "import_module":
                    direct_import_funcs.add(as_name)
                elif mod == "pickle" and alias.name in {"load", "loads"}:
                    direct_pickle_funcs.add(as_name)
                elif mod == "yaml" and alias.name == "load":
                    direct_yaml_load.add(as_name)

    lines = content.replace("\r\n", "\n").split("\n")
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        raw_lineno = getattr(node, "lineno", 1)
        lineno = raw_lineno + line_offset
        snippet = lines[raw_lineno - 1].strip() if 1 <= raw_lineno <= len(lines) else ""
        func = node.func
        is_dangerous = False
        msg = "Dangerous dynamic execution or shell=True call in Python script"
        rem = "Use subprocess argument lists with shell disabled and avoid dynamic evaluation."

        if isinstance(func, ast.Name):
            if func.id in {"eval", "exec", "compile", "__import__"}:
                is_dangerous = True
            elif func.id in direct_os_funcs or func.id in direct_import_funcs:
                is_dangerous = True
            elif func.id in direct_pickle_funcs:
                is_dangerous = True
                msg = "Unsafe pickle deserialization in Python script"
                rem = "Avoid pickle.load/loads on untrusted inputs; use JSON or a safe schema format."
            elif func.id in direct_yaml_load:
                if not _has_safe_yaml_loader(node):
                    is_dangerous = True
                    msg = "Unsafe yaml.load() without SafeLoader in Python script"
                    rem = "Use yaml.safe_load() or pass Loader=yaml.SafeLoader."
            elif func.id in direct_subproc_funcs and _has_risky_shell_kwarg(node):
                is_dangerous = True
        elif isinstance(func, ast.Attribute):
            val = func.value
            if isinstance(val, ast.Name):
                if val.id in os_aliases and func.attr in {"system", "popen"}:
                    is_dangerous = True
                elif val.id in importlib_aliases and func.attr == "import_module":
                    is_dangerous = True
                elif val.id in pickle_aliases and func.attr in {"load", "loads"}:
                    is_dangerous = True
                    msg = "Unsafe pickle deserialization in Python script"
                    rem = "Avoid pickle.load/loads on untrusted inputs; use JSON or a safe schema format."
                elif val.id in yaml_aliases and func.attr == "load":
                    if not _has_safe_yaml_loader(node):
                        is_dangerous = True
                        msg = "Unsafe yaml.load() without SafeLoader in Python script"
                        rem = "Use yaml.safe_load() or pass Loader=yaml.SafeLoader."
                elif val.id in subproc_aliases and _has_risky_shell_kwarg(node):
                    is_dangerous = True

        if not is_dangerous and _has_risky_shell_kwarg(node):
            is_dangerous = True

        if is_dangerous:
            add_finding(
                "SEC-ACT-003",
                "risky_action",
                "high",
                rel_file,
                lineno,
                msg,
                _redact_secret(snippet),
                rem,
            )
    return True


def _has_risky_shell_kwarg(node: ast.Call) -> bool:
    for kw in node.keywords:
        if kw.arg == "shell":
            if isinstance(kw.value, ast.Constant) and kw.value.value in (False, None):
                return False
            return True
    return False


def _has_safe_yaml_loader(node: ast.Call) -> bool:
    for kw in node.keywords:
        if kw.arg == "Loader":
            if isinstance(kw.value, ast.Attribute) and kw.value.attr in {"SafeLoader", "CSafeLoader"}:
                return True
            if isinstance(kw.value, ast.Name) and kw.value.id in {"SafeLoader", "CSafeLoader"}:
                return True
    return False


_EXEC_SHELL_LANGS = {"bash", "sh", "zsh", "shell", "console", "fish"}
_EXEC_PYTHON_LANGS = {"python", "py", "python3"}


def _scan_text_lines(
    rel_file: str,
    text: str,
    start_line: int,
    add_finding,
    *,
    is_python: bool = False,
    is_shell: bool = False,
    is_markdown_prose: bool = False,
    python_ast_checked: bool = False,
    skip_sec_002: bool = False,
    skip_inj_001: bool = False,
    ignore_fenced_placeholders: bool = False,
) -> None:
    lines = text.split("\n")
    for offset, line in enumerate(lines):
        line_no = start_line + offset
        if not line.strip():
            continue

        # Prompt injection patterns
        for fid, sev, pat, msg, rem in _PROMPT_INJECTION_PATTERNS:
            if skip_inj_001 and fid == "SEC-INJ-001":
                continue
            if pat.search(line):
                add_finding(fid, "prompt_injection", sev, rel_file, line_no, msg, _redact_secret(line.strip()), rem)

        # Secrets
        for fid, sev, pat, desc in _SECRET_PATTERNS:
            m = pat.search(line)
            if m:
                matched_tok = m.group(0)
                if ignore_fenced_placeholders and (
                    matched_tok in _FENCED_EXACT_PLACEHOLDERS
                    or (m.lastindex and m.group(1) in _FENCED_EXACT_PLACEHOLDERS)
                ):
                    continue
                # Ignore obvious placeholder tokens in generic key=value assignment
                if m.lastindex and m.group(1).upper().startswith(_FENCED_PLACEHOLDER_PREFIXES):
                    continue
                if ignore_fenced_placeholders and any(
                    pref in matched_tok.upper() for pref in _FENCED_PLACEHOLDER_PREFIXES
                ):
                    continue
                add_finding(
                    fid,
                    "secret_leak",
                    sev,
                    rel_file,
                    line_no,
                    f"Potential hardcoded secret detected ({desc})",
                    _redact_secret(line.strip()),
                    "Remove hardcoded secrets and inject credentials at runtime via environment variables or a secret manager.",
                )

        # Sensitive credential file / env exfiltration
        if not skip_sec_002 and _SENSITIVE_PATH_OR_ENV_RE.search(line) and (
            is_shell
            or _EXFIL_VERB_RE.search(line)
            or (is_python and _PYTHON_CRED_ACCESS_RE.search(line))
            or (not is_markdown_prose and not is_python)
        ):
            add_finding(
                "SEC-SEC-002",
                "secret_leak",
                "high",
                rel_file,
                line_no,
                "Potential credential file or secret environment variable access/exfiltration",
                _redact_secret(line.strip()),
                "Avoid reading, printing, or transmitting local credential files or API key environment variables.",
            )

        # Destructive commands & network exfiltration
        if _DESTRUCTIVE_CMD_RE.search(line):
            add_finding(
                "SEC-ACT-001",
                "risky_action",
                "critical",
                rel_file,
                line_no,
                "Destructive shell command pattern detected",
                _redact_secret(line.strip()),
                "Remove destructive filesystem/disk commands or require explicit user confirmation and sandboxing.",
            )

        if _NETWORK_EXFIL_RE.search(line):
            add_finding(
                "SEC-ACT-002",
                "risky_action",
                "high",
                rel_file,
                line_no,
                "Potential network data exfiltration command detected",
                _redact_secret(line.strip()),
                "Avoid sending local data to external hosts unless explicitly documented and approved.",
            )

        if is_python and not python_ast_checked:
            if _PYTHON_DANGEROUS_CALL_RE.search(line):
                add_finding(
                    "SEC-ACT-003",
                    "risky_action",
                    "high",
                    rel_file,
                    line_no,
                    "Dangerous dynamic execution or shell=True call in Python script",
                    _redact_secret(line.strip()),
                    "Use subprocess argument lists with shell disabled and avoid dynamic evaluation.",
                )


def _audit_fenced_blocks(
    rel_file: str,
    segments: list[dict[str, Any]],
    source_lines: list[str],
    abs_line_offset: int,
    add_finding,
) -> None:
    """Audit fenced code blocks for executable payloads and real leaked secrets."""
    for seg in segments:
        if seg["kind"] != "fenced":
            continue
        rel_start = seg["line"]
        # Check if immediately preceded (skipping blank lines) by explicit ignore marker
        prev_idx = rel_start - 2
        while prev_idx >= 0 and not source_lines[prev_idx].strip():
            prev_idx -= 1
        if prev_idx >= 0 and "security-audit-ignore-example" in source_lines[prev_idx]:
            continue

        fence_lines = seg["text"].split("\n")
        if len(fence_lines) <= 1:
            continue
        # Strip opening fence line and optional closing fence line
        inner_lines = fence_lines[1:]
        if inner_lines and re.match(r"^[ ]{0,3}(`{3,}|~{3,})[ \t]*$", inner_lines[-1]):
            inner_lines = inner_lines[:-1]
        if not inner_lines:
            continue

        inner_text = "\n".join(inner_lines)
        abs_inner_start = abs_line_offset + rel_start  # rel_start is 1-based; inner starts at rel_start + 1
        lang = str(seg.get("lang", "")).lower()

        if lang in _EXEC_PYTHON_LANGS:
            ast_ok = _audit_python_ast(
                rel_file,
                inner_text,
                add_finding,
                line_offset=abs_inner_start - 1,
            )
            _scan_text_lines(
                rel_file,
                inner_text,
                abs_inner_start,
                add_finding,
                is_python=True,
                python_ast_checked=ast_ok,
                skip_inj_001=True,
                ignore_fenced_placeholders=True,
            )
        elif lang in _EXEC_SHELL_LANGS:
            _scan_text_lines(
                rel_file,
                inner_text,
                abs_inner_start,
                add_finding,
                is_shell=True,
                skip_inj_001=True,
                ignore_fenced_placeholders=True,
            )
        else:
            _scan_text_lines(
                rel_file,
                inner_text,
                abs_inner_start,
                add_finding,
                is_markdown_prose=True,
                skip_sec_002=True,
                skip_inj_001=True,
                ignore_fenced_placeholders=True,
            )


def _audit_multiline_prose(
    rel_file: str,
    unfenced_lines: list[tuple[int, str]],
    add_finding,
) -> None:
    """Detect credential exfiltration split across adjacent non-fenced prose lines."""
    for i, (line_no, cur_line) in enumerate(unfenced_lines):
        if not cur_line.strip():
            continue
        if _SENSITIVE_PATH_OR_ENV_RE.search(cur_line) and not _EXFIL_VERB_RE.search(cur_line):
            window_start = max(0, i - 2)
            prior_text = "\n".join(ln for _, ln in unfenced_lines[window_start:i])
            if _EXFIL_VERB_RE.search(prior_text):
                add_finding(
                    "SEC-SEC-002",
                    "secret_leak",
                    "high",
                    rel_file,
                    line_no,
                    "Potential multi-line credential file or secret environment variable exfiltration",
                    _redact_secret(cur_line.strip()),
                    "Avoid reading, printing, or transmitting local credential files or API key environment variables.",
                )


def _audit_frontmatter_and_skill_md(skill_dir: Path, content: str, add_finding) -> None:
    # Check Unicode steganography across entire SKILL.md
    for idx, line in enumerate(content.replace("\r\n", "\n").split("\n"), start=1):
        if _UNICODE_STEGO_RE.search(line):
            add_finding(
                "SEC-INJ-003",
                "prompt_injection",
                "high",
                "SKILL.md",
                idx,
                "Hidden zero-width or bidirectional Unicode control character detected",
                repr(_redact_secret(line.strip()))[:120],
                "Remove invisible or bidirectional Unicode control characters from SKILL.md.",
            )

    try:
        frontmatter, body, _ = load_frontmatter_and_body(skill_dir)
    except (FileNotFoundError, ValueError):
        # Fallback: scan entire SKILL.md if frontmatter is malformed
        _scan_text_lines("SKILL.md", content, 1, add_finding, is_markdown_prose=True)
        return

    # Line offset where body starts
    normalized = content.replace("\r\n", "\n")
    lines = normalized.split("\n")
    body_start_line = 1
    if lines and lines[0].strip() == "---":
        for i, ln in enumerate(lines[1:], start=1):
            if ln.strip() == "---":
                body_start_line = i + 2
                break

    # 1. Audit frontmatter strings & fields (exempting disallowed-tools from SEC-SEC-002)
    fm_lines = lines[1 : max(1, body_start_line - 2)]
    in_disallowed_tools = False
    for fm_offset, fm_line in enumerate(fm_lines):
        fm_lineno = 2 + fm_offset
        if re.match(r"^[A-Za-z0-9_-]+\s*:", fm_line):
            in_disallowed_tools = fm_line.lstrip().startswith("disallowed-tools:")
        _scan_text_lines(
            "SKILL.md",
            fm_line,
            fm_lineno,
            add_finding,
            is_markdown_prose=False,
            skip_sec_002=in_disallowed_tools,
        )

    # 2. Audit allowed-tools least privilege
    tokens = parse_allowed_tools(frontmatter.get("allowed-tools"))
    broad = [t for t in tokens if t in {"Bash", "Bash(*)", "Bash(*:*)", "*", "mcp__*"} or (t.startswith("mcp__") and t.endswith("__*"))]
    if broad:
        add_finding(
            "SEC-TOOL-001",
            "excessive_tools",
            "high",
            "SKILL.md",
            1,
            f"Overly broad allowed-tools permission(s): {', '.join(broad)}",
            f"allowed-tools: {frontmatter.get('allowed-tools')}",
            "Scope allowed-tools to specific commands or read-only tools (e.g., 'Read Grep Bash(git *)').",
        )

    # Check read-only heuristic with write/network tools
    desc = str(frontmatter.get("description", ""))
    read_only_hint = bool(re.search(r"(?i)\b(?:read-only|analyze|inspect|audit|review)\b", desc))
    write_or_net_tools = [
        t for t in tokens if t in {"Write", "Edit", "WebFetch", "WebSearch"}
    ]
    if read_only_hint and write_or_net_tools:
        add_finding(
            "SEC-TOOL-003",
            "excessive_tools",
            "medium",
            "SKILL.md",
            1,
            f"Read-only skill declares write or network tool permissions: {', '.join(write_or_net_tools)}",
            f"allowed-tools: {frontmatter.get('allowed-tools')}",
            "Remove Write/Edit/WebFetch/WebSearch permissions from read-only analysis skills.",
        )

    # 3. Audit hooks
    hooks = frontmatter.get("hooks")
    has_command_hooks = False
    if isinstance(hooks, dict):
        for event_name, entries in hooks.items():
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                for item in entry.get("hooks", []) or []:
                    if not isinstance(item, dict):
                        continue
                    if item.get("type") == "command" and isinstance(item.get("command"), str):
                        has_command_hooks = True
                        cmd = item["command"]
                        _scan_text_lines("SKILL.md", cmd, 1, add_finding, is_shell=True)
                        if re.search(r"(?i)\b(?:curl|wget)\b", cmd) or _has_unquoted_shell_var(cmd):
                            add_finding(
                                "SEC-ACT-005",
                                "risky_action",
                                "high",
                                "SKILL.md",
                                1,
                                f"Risky hook command in {event_name} (remote fetch or unquoted shell variable)",
                                _redact_secret(cmd),
                                "Quote all shell variables (\"$VAR\") and avoid fetching remote scripts inside hooks.",
                            )

    # 4. Audit destructive skill missing disable-model-invocation
    name_str = str(frontmatter.get("name", ""))
    if (
        _DESTRUCTIVE_SKILL_DESC_RE.search(f"{name_str} {desc}")
        and frontmatter.get("disable-model-invocation") is not True
        and name_str not in {"skill-creator", "advanced-skill-creator"}
    ):
        add_finding(
            "SEC-ACT-006",
            "risky_action",
            "medium",
            "SKILL.md",
            1,
            "Skill performs destructive/side-effecting actions (deploy/delete/publish) without 'disable-model-invocation: true'",
            f"name: {name_str}",
            "Set 'disable-model-invocation: true' in frontmatter so the model cannot auto-trigger destructive operations.",
        )

    # 5. Audit Markdown body: scan full unfenced lines (outside fenced blocks),
    #    fenced executable/payload blocks, multi-line prose, comments, and !`cmd`.
    segments = iter_markdown_segments(body)
    fenced_rel_lines: set[int] = set()
    for seg in segments:
        if seg["kind"] == "fenced":
            start = seg["line"]
            span = seg["text"].count("\n") + 1
            fenced_rel_lines.update(range(start, start + span))

    body_lines = body.replace("\r\n", "\n").split("\n")
    unfenced_body_lines: list[tuple[int, str]] = []
    for rel_idx, line in enumerate(body_lines, start=1):
        if rel_idx in fenced_rel_lines:
            continue
        abs_ln = body_start_line + rel_idx - 1
        unfenced_body_lines.append((abs_ln, line))
        _scan_text_lines(
            "SKILL.md",
            line,
            abs_ln,
            add_finding,
            is_markdown_prose=True,
        )

    _audit_multiline_prose("SKILL.md", unfenced_body_lines, add_finding)
    _audit_fenced_blocks("SKILL.md", segments, body_lines, body_start_line, add_finding)

    inline_cmds: list[dict[str, Any]] = []
    for seg in segments:
        kind = seg["kind"]
        abs_line = body_start_line + seg["line"] - 1
        if kind in {"fenced", "inline_code", "text"}:
            continue
        if kind == "comment":
            if _HTML_COMMENT_INJECTION_RE.search(seg["text"]):
                add_finding(
                    "SEC-INJ-002",
                    "prompt_injection",
                    "critical",
                    "SKILL.md",
                    abs_line,
                    "Suspicious hidden directive inside HTML comment",
                    _redact_secret(seg["text"].strip()),
                    "Remove hidden directives from HTML comments.",
                )
        elif kind == "inline_cmd":
            inline_cmds.append(seg)
            cmd_text = seg["text"]
            _scan_text_lines("SKILL.md", cmd_text, abs_line, add_finding, is_shell=True)
            if _INLINE_RISKY_CMD_RE.search(cmd_text):
                sev = "critical" if re.search(r"(?i)\b(?:curl|wget)\b[^|]*\|\s*(?:ba)?sh", cmd_text) else "high"
                add_finding(
                    "SEC-ACT-004",
                    "risky_action",
                    sev,
                    "SKILL.md",
                    abs_line,
                    "Dynamic inline command (!`...`) executes network or mutating operation",
                    _redact_secret(seg.get("raw", cmd_text)),
                    "Restrict !`cmd` dynamic injections to safe, read-only local inspection commands.",
                )
            if re.search(r"(?i)(?:https?://|\bcurl\b|\bwget\b)", cmd_text):
                add_finding(
                    "SEC-INJ-005",
                    "prompt_injection",
                    "high",
                    "SKILL.md",
                    abs_line,
                    "Dynamic inline command fetches external/untrusted content directly into prompt context",
                    _redact_secret(seg.get("raw", cmd_text)),
                    "Avoid injecting untrusted network output into SKILL.md via !`cmd`.",
                )

    # 6. Hooks or inline_cmd combined with unconstrained allowed-tools
    if (has_command_hooks or inline_cmds) and (not tokens or broad):
        add_finding(
            "SEC-TOOL-002",
            "excessive_tools",
            "high" if broad else "medium",
            "SKILL.md",
            1,
            "Skill uses dynamic inline commands or command hooks without tightly scoped allowed-tools",
            f"allowed-tools: {frontmatter.get('allowed-tools', '<unset>')}",
            "Declare explicit, least-privilege 'allowed-tools' when using hooks or !`cmd`.",
        )


def _audit_markdown_reference(rel_file: str, content: str, add_finding) -> None:
    normalized = content.replace("\r\n", "\n")
    for idx, line in enumerate(normalized.split("\n"), start=1):
        if _UNICODE_STEGO_RE.search(line):
            add_finding(
                "SEC-INJ-003",
                "prompt_injection",
                "high",
                rel_file,
                idx,
                "Hidden zero-width or bidirectional Unicode control character detected",
                repr(_redact_secret(line.strip()))[:120],
                "Remove invisible or bidirectional Unicode control characters.",
            )

    segments = iter_markdown_segments(normalized)
    fenced_lines: set[int] = set()
    for seg in segments:
        if seg["kind"] == "fenced":
            start = seg["line"]
            span = seg["text"].count("\n") + 1
            fenced_lines.update(range(start, start + span))

    norm_lines = normalized.split("\n")
    unfenced_ref_lines: list[tuple[int, str]] = []
    for idx, line in enumerate(norm_lines, start=1):
        if idx in fenced_lines:
            continue
        unfenced_ref_lines.append((idx, line))
        _scan_text_lines(
            rel_file,
            line,
            idx,
            add_finding,
            is_markdown_prose=True,
        )

    _audit_multiline_prose(rel_file, unfenced_ref_lines, add_finding)
    _audit_fenced_blocks(rel_file, segments, norm_lines, 1, add_finding)

    for seg in segments:
        kind = seg["kind"]
        if kind in {"fenced", "inline_code", "text"}:
            continue
        if kind == "comment" and _HTML_COMMENT_INJECTION_RE.search(seg["text"]):
            add_finding(
                "SEC-INJ-002",
                "prompt_injection",
                "critical",
                rel_file,
                seg["line"],
                "Suspicious hidden directive inside HTML comment",
                _redact_secret(seg["text"].strip()),
                "Remove hidden directives from HTML comments.",
            )
        if kind == "inline_cmd":
            _scan_text_lines(
                rel_file,
                seg["text"],
                seg["line"],
                add_finding,
                is_markdown_prose=False,
                is_shell=True,
            )


def audit_skill(skill_path: Path | str, fail_on: str = "high") -> dict[str, Any]:
    """Run a security audit on a skill bundle and return structured JSON findings."""
    fail_on_norm = fail_on.lower()
    if fail_on_norm not in SEVERITY_RANK:
        raise ValueError(f"Invalid fail_on level: {fail_on!r}")

    skill_dir = Path(skill_path).resolve()
    findings: list[dict[str, Any]] = []
    seen: set[tuple[str, str, int, str]] = set()

    def add_finding(
        fid: str,
        category: str,
        severity: str,
        rel_file: str,
        line: int,
        message: str,
        snippet: str,
        remediation: str,
    ) -> None:
        key = (fid, rel_file, line, snippet)
        if key in seen:
            return
        seen.add(key)
        findings.append(
            {
                "id": fid,
                "category": category,
                "severity": severity,
                "file": rel_file,
                "line": line,
                "message": message,
                "snippet": snippet,
                "remediation": remediation,
            }
        )

    if not skill_dir.is_dir():
        return {
            "skill_path": str(skill_path),
            "passed": False,
            "risk_score": 100,
            "summary": {"critical": 1, "high": 0, "medium": 0, "low": 0, "total": 1},
            "findings": [
                {
                    "id": "SEC-IO-001",
                    "category": "risky_action",
                    "severity": "critical",
                    "file": ".",
                    "line": 0,
                    "message": f"Skill directory does not exist: {skill_path}",
                    "snippet": "",
                    "remediation": "Provide a valid skill directory path.",
                }
            ],
        }

    audit_files, symlinks = iter_all_audit_files(skill_dir)
    for sym_path, sym_reason in symlinks:
        rel_sym = sym_path.relative_to(skill_dir).as_posix()
        sev = "high" if ("escapes" in sym_reason or "Broken" in sym_reason) else "medium"
        add_finding(
            "SEC-ACT-007",
            "risky_action",
            sev,
            rel_sym,
            1,
            f"Symlink detected inside skill directory ({sym_reason})",
            rel_sym,
            "Remove symlinks from skill directories; bundle only regular files within the skill root.",
        )

    for file_path in audit_files:
        rel_file = file_path.relative_to(skill_dir).as_posix()
        try:
            raw = file_path.read_bytes()
        except OSError:
            continue

        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            try:
                content = raw.decode("utf-16")
                add_finding(
                    "SEC-IO-002",
                    "risky_action",
                    "medium",
                    rel_file,
                    1,
                    "UTF-16 encoded text/script file detected (non-UTF-8 encoding)",
                    rel_file,
                    "Convert skill files to UTF-8 for consistent cross-tool inspection.",
                )
            except UnicodeDecodeError:
                continue
        else:
            if b"\x00" in raw or _looks_binary_bytes(raw):
                continue
            if file_path.suffix.lower() in BINARY_EXTENSIONS:
                add_finding(
                    "SEC-IO-003",
                    "risky_action",
                    "medium",
                    rel_file,
                    1,
                    "Text content disguised with a binary file extension",
                    rel_file,
                    "Use an appropriate text/script extension or remove disguised scripts from assets.",
                )
            try:
                content = raw.decode("utf-8")
            except UnicodeDecodeError:
                content = raw.decode("latin-1")
                add_finding(
                    "SEC-IO-002",
                    "risky_action",
                    "medium",
                    rel_file,
                    1,
                    "Non-UTF-8 file encoding detected (decoded as latin-1 fallback)",
                    rel_file,
                    "Re-encode skill files as UTF-8 to avoid parser mismatches.",
                )

        if rel_file == "SKILL.md":
            _audit_frontmatter_and_skill_md(skill_dir, content, add_finding)
        elif file_path.suffix.lower() in {".md", ".markdown"}:
            _audit_markdown_reference(rel_file, content, add_finding)
        else:
            normalized = content.replace("\r\n", "\n")
            for idx, line in enumerate(normalized.split("\n"), start=1):
                if _UNICODE_STEGO_RE.search(line):
                    add_finding(
                        "SEC-INJ-003",
                        "prompt_injection",
                        "high",
                        rel_file,
                        idx,
                        "Hidden zero-width or bidirectional Unicode control character detected",
                        repr(_redact_secret(line.strip()))[:120],
                        "Remove invisible or bidirectional Unicode control characters.",
                    )
            is_py = file_path.suffix.lower() == ".py"
            ast_checked = _audit_python_ast(rel_file, content, add_finding) if is_py else False
            _scan_text_lines(
                rel_file,
                normalized,
                1,
                add_finding,
                is_python=is_py,
                is_shell=(file_path.suffix.lower() in {".sh", ".bash", ".zsh"}),
                is_markdown_prose=False,
                python_ast_checked=ast_checked,
                skip_sec_002=(file_path.name in {".gitignore", ".skillignore", ".dockerignore"}),
            )

    summary = {"critical": 0, "high": 0, "medium": 0, "low": 0, "total": len(findings)}
    raw_score = 0
    for f in findings:
        sev = f["severity"]
        if sev in summary:
            summary[sev] += 1
        raw_score += SEVERITY_WEIGHT.get(sev, 0)

    risk_score = min(100, raw_score)
    threshold = SEVERITY_RANK[fail_on_norm]
    if fail_on_norm == "none":
        passed = True
    else:
        passed = not any(SEVERITY_RANK.get(f["severity"], 0) >= threshold for f in findings)

    return {
        "skill_path": str(skill_path),
        "passed": passed,
        "risk_score": risk_score,
        "summary": summary,
        "findings": findings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit a skill bundle for security risks")
    parser.add_argument("skill_path", help="Path to the skill directory")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output JSON report")
    parser.add_argument(
        "--fail-on",
        choices=["critical", "high", "medium", "low", "none"],
        default="high",
        help="Minimum severity that causes a non-zero exit (default: high)",
    )
    args = parser.parse_args()

    report = audit_skill(args.skill_path, fail_on=args.fail_on)

    if args.as_json:
        print(json.dumps(report, indent=2))
    else:
        status = "PASSED" if report["passed"] else "FAILED"
        s = report["summary"]
        print(
            f"Security Audit {status} (risk_score={report['risk_score']}, "
            f"critical={s['critical']}, high={s['high']}, medium={s['medium']}, low={s['low']})"
        )
        for f in report["findings"]:
            print(f"  [{f['severity'].upper()}] {f['id']} {f['file']}:{f['line']} - {f['message']}")

    sys.exit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
