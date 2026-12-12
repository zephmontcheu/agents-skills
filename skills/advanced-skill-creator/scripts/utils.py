# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Shared utilities for skill-creator scripts."""

from __future__ import annotations

import fnmatch
import os
import re
import sys
from pathlib import Path
from typing import Any

# Ensure `scripts.*` imports work whether invoked via `uv run scripts/<name>.py`
# or `uv run -m scripts.<name>`.
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import yaml  # noqa: E402

BUILTIN_EXCLUDE_DIRS = {"__pycache__", "node_modules", ".venv"}
BUILTIN_ROOT_EXCLUDE_DIRS = {"evals", "tests", "fixtures"}
BUILTIN_EXCLUDE_FILES = {".DS_Store", ".skillignore"}
BUILTIN_EXCLUDE_GLOBS = {"*.pyc", "*.skill"}


def _split_frontmatter(content: str) -> tuple[str, str]:
    """Split a SKILL.md string into (frontmatter_yaml_text, body_markdown)."""
    if content.startswith("\ufeff"):
        content = content[1:]
    normalized = content.replace("\r\n", "\n")
    lines = normalized.split("\n")

    if not lines or lines[0].rstrip(" \t") != "---":
        raise ValueError("SKILL.md missing frontmatter (no opening ---)")

    end_idx = None
    for i, line in enumerate(lines[1:], start=1):
        if not line.startswith((" ", "\t")) and line.rstrip(" \t") in ("---", "..."):
            end_idx = i
            break

    if end_idx is None:
        raise ValueError("SKILL.md missing frontmatter (no closing ---)")

    frontmatter_text = "\n".join(lines[1:end_idx])
    body_text = "\n".join(lines[end_idx + 1 :])
    return frontmatter_text, body_text


def load_frontmatter_and_body(skill_path: Path | str) -> tuple[dict[str, Any], str, str]:
    """Load SKILL.md and return (frontmatter_dict, body_markdown, full_content)."""
    skill_dir = Path(skill_path)
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        raise FileNotFoundError(f"SKILL.md not found in {skill_dir}")

    content = skill_md.read_text(encoding="utf-8")
    frontmatter_text, body = _split_frontmatter(content)

    try:
        parsed = yaml.safe_load(frontmatter_text)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML in frontmatter: {exc}") from exc

    if parsed is None:
        parsed = {}
    if not isinstance(parsed, dict):
        raise ValueError("Frontmatter must be a YAML dictionary")

    return parsed, body, content


def parse_skill_md(skill_path: Path | str) -> tuple[str, str, str]:
    """Parse a SKILL.md file, returning (name, description, full_content)."""
    skill_dir = Path(skill_path)
    content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    frontmatter_text, _ = _split_frontmatter(content)

    try:
        parsed = yaml.safe_load(frontmatter_text)
        if isinstance(parsed, dict):
            name = parsed.get("name", "")
            desc = parsed.get("description", "")
            name_str = str(name).strip() if name is not None else ""
            desc_str = str(desc).strip() if desc is not None else ""
            return name_str, desc_str, content
    except yaml.YAMLError:
        pass

    # Fallback line parser (preserves baseline tolerance for unquoted colons in legacy files)
    name = ""
    description = ""
    frontmatter_lines = frontmatter_text.split("\n")
    i = 0
    while i < len(frontmatter_lines):
        line = frontmatter_lines[i]
        if line.startswith("name:"):
            name = line[len("name:") :].strip().strip('"').strip("'")
        elif line.startswith("description:"):
            value = line[len("description:") :].strip()
            if value in (">", "|", ">-", "|-"):
                continuation_lines: list[str] = []
                i += 1
                while i < len(frontmatter_lines) and (
                    frontmatter_lines[i].startswith("  ")
                    or frontmatter_lines[i].startswith("\t")
                ):
                    continuation_lines.append(frontmatter_lines[i].strip())
                    i += 1
                description = " ".join(continuation_lines)
                continue
            description = value.strip('"').strip("'")
        i += 1

    return name, description, content


def iter_markdown_segments(body: str) -> list[dict[str, Any]]:
    """Split Markdown body into segments with line numbers and context kinds.

    Kinds:
      - 'fenced': inside ``` or ~~~ fenced code block
      - 'comment': HTML comment <!-- ... --> outside fenced blocks / inline code
      - 'inline_code': backtick code span (`...` or ``...``) outside fences/comments
      - 'inline_cmd': live !`cmd` dynamic injection expression
      - 'text': active unfenced prose/instructions
    """
    normalized = body.replace("\r\n", "\n")
    lines = normalized.split("\n")
    segments: list[dict[str, Any]] = []

    in_fence = False
    fence_char = ""
    fence_len = 0
    fence_start_line = 1
    fence_lang = ""
    fence_lines: list[str] = []

    active_chunks: list[tuple[int, str]] = []

    def _flush_active_chunks() -> None:
        nonlocal active_chunks
        if not active_chunks:
            return
        combined = "\n".join(text for _, text in active_chunks)
        line_offsets: list[tuple[int, int]] = []
        pos = 0
        for line_no, text in active_chunks:
            line_offsets.append((pos, line_no))
            pos += len(text) + 1

        def _line_at(index: int) -> int:
            ln = line_offsets[0][1]
            for offset, no in line_offsets:
                if offset <= index:
                    ln = no
                else:
                    break
            return ln

        i = 0
        n = len(combined)
        text_buf: list[str] = []
        text_start = 0

        def _flush_text() -> None:
            if text_buf:
                segments.append(
                    {
                        "kind": "text",
                        "text": "".join(text_buf),
                        "line": _line_at(text_start),
                    }
                )
                text_buf.clear()

        while i < n:
            # HTML comment outside inline code
            if combined.startswith("<!--", i):
                _flush_text()
                end = combined.find("-->", i + 4)
                if end == -1:
                    comment_text = combined[i:]
                    i = n
                else:
                    comment_text = combined[i : end + 3]
                    i = end + 3
                segments.append(
                    {
                        "kind": "comment",
                        "text": comment_text,
                        "line": _line_at(i - len(comment_text)),
                    }
                )
                text_start = i
                continue

            # Backslash escape
            if combined[i] == "\\" and i + 1 < n:
                if not text_buf:
                    text_start = i
                text_buf.append(combined[i : i + 2])
                i += 2
                continue

            # Live dynamic injection !`cmd`
            if combined[i] == "!" and i + 1 < n and combined[i + 1] == "`":
                # Count backticks after '!'
                bt_start = i + 1
                bt_end = bt_start
                while bt_end < n and combined[bt_end] == "`":
                    bt_end += 1
                tick_count = bt_end - bt_start

                # Common case: !`...` (single backtick) or !``...``
                # Look for matching closing backticks on the same line (or before double newline)
                close_seq = "`" * tick_count
                search_pos = bt_end
                found_close = -1
                while search_pos < n:
                    idx = combined.find(close_seq, search_pos)
                    if idx == -1:
                        break
                    # Ensure exact tick_count (not part of longer backtick run)
                    after = idx + tick_count
                    if (idx == bt_end or combined[idx - 1] != "`") and (
                        after >= n or combined[after] != "`"
                    ):
                        # Single-line inline command check
                        if "\n" not in combined[bt_end:idx]:
                            found_close = idx
                        break
                    search_pos = idx + 1

                if found_close != -1:
                    _flush_text()
                    cmd_text = combined[bt_end:found_close]
                    segments.append(
                        {
                            "kind": "inline_cmd",
                            "text": cmd_text,
                            "raw": combined[i : found_close + tick_count],
                            "line": _line_at(i),
                        }
                    )
                    i = found_close + tick_count
                    text_start = i
                    continue
                elif tick_count == 2:
                    # Empty inline command `!`` anywhere in body
                    _flush_text()
                    segments.append(
                        {
                            "kind": "inline_cmd",
                            "text": "",
                            "raw": "!``",
                            "line": _line_at(i),
                        }
                    )
                    i = bt_end
                    text_start = i
                    continue

            # Inline code span (`...` or ``...``) NOT preceded by '!'
            if combined[i] == "`":
                bt_end = i
                while bt_end < n and combined[bt_end] == "`":
                    bt_end += 1
                tick_count = bt_end - i
                close_seq = "`" * tick_count
                search_pos = bt_end
                found_close = -1
                while search_pos < n:
                    idx = combined.find(close_seq, search_pos)
                    if idx == -1:
                        break
                    after = idx + tick_count
                    if (idx == bt_end or combined[idx - 1] != "`") and (
                        after >= n or combined[after] != "`"
                    ):
                        found_close = idx
                        break
                    search_pos = idx + 1

                if found_close != -1:
                    _flush_text()
                    segments.append(
                        {
                            "kind": "inline_code",
                            "text": combined[i : found_close + tick_count],
                            "line": _line_at(i),
                        }
                    )
                    i = found_close + tick_count
                    text_start = i
                    continue

            if not text_buf:
                text_start = i
            text_buf.append(combined[i])
            i += 1

        _flush_text()
        active_chunks = []

    fence_open_re = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})(.*)$")

    for idx, line in enumerate(lines, start=1):
        if not in_fence:
            m = fence_open_re.match(line)
            if m:
                seq = m.group(1)
                info = m.group(2)
                # CommonMark: backtick fence info string cannot contain backticks
                if not (seq[0] == "`" and "`" in info):
                    _flush_active_chunks()
                    in_fence = True
                    fence_char = seq[0]
                    fence_len = len(seq)
                    fence_start_line = idx
                    fence_lang = info.strip().split()[0].lower() if info.strip() else ""
                    fence_lines = [line]
                    continue
            active_chunks.append((idx, line))
        else:
            fence_lines.append(line)
            stripped = line.lstrip(" ")
            indent = len(line) - len(stripped)
            if (
                indent <= 3
                and stripped
                and all(ch == fence_char for ch in stripped.rstrip(" \t"))
                and len(stripped.rstrip(" \t")) >= fence_len
            ):
                segments.append(
                    {
                        "kind": "fenced",
                        "lang": fence_lang,
                        "text": "\n".join(fence_lines),
                        "line": fence_start_line,
                    }
                )
                in_fence = False
                fence_lang = ""
                fence_lines = []

    if in_fence and fence_lines:
        segments.append(
            {
                "kind": "fenced",
                "lang": fence_lang,
                "text": "\n".join(fence_lines),
                "line": fence_start_line,
            }
        )
    else:
        _flush_active_chunks()

    return segments


def extract_inline_commands(body: str) -> list[str]:
    """Extract live dynamic-injection !`cmd` expressions from Markdown body.

    Skips fenced code blocks (``` / ~~~), HTML comments (<!-- ... -->),
    inline code spans (`...` / ``...``), and backslash-escaped \\!.
    """
    return [
        seg["text"]
        for seg in iter_markdown_segments(body)
        if seg["kind"] == "inline_cmd"
    ]


def parse_allowed_tools(value: str | list[Any] | None) -> list[str]:
    """Normalize space/comma-delimited string or YAML list into tool tokens.

    Preserves parenthesized patterns containing spaces, e.g. 'Bash(git *)'.
    """
    if value is None:
        return []

    raw_items: list[str]
    if isinstance(value, list):
        raw_items = [str(item).strip() for item in value if str(item).strip()]
    elif isinstance(value, str):
        raw_items = [value]
    else:
        return []

    tokens: list[str] = []
    for raw in raw_items:
        buf: list[str] = []
        depth = 0
        for ch in raw:
            if ch == "(":
                depth += 1
                buf.append(ch)
            elif ch == ")":
                depth = max(0, depth - 1)
                buf.append(ch)
            elif depth == 0 and (ch.isspace() or ch == ","):
                if buf:
                    tokens.append("".join(buf))
                    buf.clear()
            else:
                buf.append(ch)
        if buf:
            tokens.append("".join(buf))
    return tokens


def load_skillignore(skill_path: Path | str) -> list[str]:
    """Read .skillignore patterns (ignoring blank lines and # comments)."""
    ignore_file = Path(skill_path) / ".skillignore"
    if not ignore_file.exists():
        return []
    patterns: list[str] = []
    for line in ignore_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        patterns.append(stripped)
    return patterns


def is_path_excluded(
    rel_path: Path,
    ignore_patterns: list[str] | None = None,
) -> bool:
    """Determine if a skill-relative path should be excluded from bundle/packaging."""
    parts = rel_path.parts
    if not parts:
        return False

    # Exclude any hidden file or directory (.*), including .skillignore itself
    if any(part.startswith(".") for part in parts):
        return True

    # Exclude built-in dev/cache directories anywhere
    if any(part in BUILTIN_EXCLUDE_DIRS for part in parts):
        return True

    # Exclude *-workspace directories anywhere
    if any(fnmatch.fnmatch(part, "*-workspace") for part in parts[:-1]) or fnmatch.fnmatch(
        parts[-1], "*-workspace"
    ):
        return True

    # Exclude root-level evals/tests/fixtures
    if parts[0] in BUILTIN_ROOT_EXCLUDE_DIRS:
        return True

    name = rel_path.name
    if name in BUILTIN_EXCLUDE_FILES:
        return True
    if any(fnmatch.fnmatch(name, pat) for pat in BUILTIN_EXCLUDE_GLOBS):
        return True

    posix = rel_path.as_posix()
    for pat in ignore_patterns or []:
        is_dir_pat = pat.endswith("/")
        clean = pat.rstrip("/")
        if not clean:
            continue
        if is_dir_pat:
            if "/" in clean:
                if posix == clean or posix.startswith(clean + "/"):
                    return True
            else:
                if any(fnmatch.fnmatch(part, clean) for part in parts):
                    return True
        else:
            if "/" in clean:
                if fnmatch.fnmatch(posix, clean) or posix.startswith(clean + "/"):
                    return True
            else:
                if fnmatch.fnmatch(name, clean) or any(
                    fnmatch.fnmatch(part, clean) for part in parts[:-1]
                ):
                    return True

    return False


def _check_symlink_safety(path: Path, root: Path) -> str | None:
    """Return a reason string if `path` is a symlink (escaping or internal), else None."""
    if not path.is_symlink():
        return None
    try:
        resolved = path.resolve(strict=True)
    except OSError:
        return "Broken symlink inside skill directory"
    if not resolved.is_relative_to(root):
        return f"Symlink escapes skill root: {resolved}"
    return f"Symlink inside skill directory points to: {resolved}"


def iter_all_audit_files(
    skill_path: Path | str,
    *,
    include_dev_dirs: bool = False,
) -> tuple[list[Path], list[tuple[Path, str]]]:
    """Return (all_regular_files, symlinks) across the skill dir for security auditing.

    Does NOT apply `.skillignore` and does NOT skip hidden `.*` files/dirs; only prunes
    VCS/runtime environment directories (`.git`, `.venv`, `__pycache__`, `node_modules`)
    and root-level test/eval directories (`evals`, `tests`, `fixtures`) unless
    `include_dev_dirs=True`.
    """
    root = Path(skill_path).resolve()
    if not root.is_dir():
        return [], []

    skip_dirs = {".git", ".venv", "__pycache__", "node_modules"}
    files: list[Path] = []
    symlinks: list[tuple[Path, str]] = []

    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        cur = Path(dirpath)
        at_root = cur == root
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            if dname in skip_dirs:
                continue
            dpath = cur / dname
            sym_reason = _check_symlink_safety(dpath, root)
            if sym_reason is not None:
                symlinks.append((dpath, sym_reason))
                continue
            if not include_dev_dirs and at_root and dname in BUILTIN_ROOT_EXCLUDE_DIRS:
                continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            fpath = cur / fname
            sym_reason = _check_symlink_safety(fpath, root)
            if sym_reason is not None:
                symlinks.append((fpath, sym_reason))
                continue
            if fpath.is_file():
                files.append(fpath)

    return sorted(files), symlinks


def find_bundle_symlinks(skill_path: Path | str) -> list[tuple[Path, str]]:
    """Return symlinks found anywhere within the non-excluded bundle tree."""
    root = Path(skill_path).resolve()
    if not root.is_dir():
        return []

    ignore_patterns = load_skillignore(root)
    symlinks: list[tuple[Path, str]] = []

    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        cur = Path(dirpath)
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            dpath = cur / dname
            rel = dpath.relative_to(root)
            if is_path_excluded(rel, ignore_patterns):
                continue
            sym_reason = _check_symlink_safety(dpath, root)
            if sym_reason is not None:
                symlinks.append((dpath, sym_reason))
                continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            fpath = cur / fname
            rel = fpath.relative_to(root)
            if is_path_excluded(rel, ignore_patterns):
                continue
            sym_reason = _check_symlink_safety(fpath, root)
            if sym_reason is not None:
                symlinks.append((fpath, sym_reason))

    return symlinks


def iter_skill_bundle_files(skill_path: Path | str) -> list[Path]:
    """Return sorted list of non-symlink files belonging to the skill bundle."""
    root = Path(skill_path).resolve()
    if not root.is_dir():
        return []

    ignore_patterns = load_skillignore(root)
    files: list[Path] = []

    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        cur = Path(dirpath)
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            dpath = cur / dname
            if dpath.is_symlink():
                continue
            rel = dpath.relative_to(root)
            if is_path_excluded(rel, ignore_patterns):
                continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            fpath = cur / fname
            if fpath.is_symlink() or not fpath.is_file():
                continue
            rel = fpath.relative_to(root)
            if is_path_excluded(rel, ignore_patterns):
                continue
            try:
                if not fpath.resolve(strict=True).is_relative_to(root):
                    continue
            except OSError:
                continue
            files.append(fpath)

    return sorted(files)
