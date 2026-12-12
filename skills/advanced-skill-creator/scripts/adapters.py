#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Agnostic harness adapters for skill evaluation and execution."""

from __future__ import annotations

import json
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

# Ensure `scripts.*` imports work whether invoked via `uv run scripts/<name>.py`
# or `uv run -m scripts.<name>`.
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.utils import iter_skill_bundle_files, parse_skill_md  # noqa: E402


@dataclass
class AdapterProbe:
    """Result of probing a CLI/harness adapter for availability and auth."""

    harness: str
    available: bool
    authenticated: bool
    version: str | None
    reason: str


@dataclass
class TriggerOutcome:
    """Result of a single trigger / routing query."""

    triggered: bool
    triggered_skill: str | None
    raw_events: list[dict[str, Any]] = field(default_factory=list)
    latency_ms: int = 0
    error: str | None = None


@dataclass
class TurnOutcome:
    """Result of a single prompt execution / conversation turn."""

    response_text: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    triggered_skills: list[str] = field(default_factory=list)
    tokens: int = 0
    duration_ms: int = 0
    session_id: str | None = None
    raw_events: list[dict[str, Any]] = field(default_factory=list)


class HarnessAdapter(ABC):
    """Abstract base class for agent harness adapters."""

    name: str

    @abstractmethod
    def probe(self) -> AdapterProbe:
        """Fast, non-hanging check of binary availability and authentication."""

    @abstractmethod
    def run_trigger_query(
        self,
        query: str,
        skill_name: str,
        skill_description: str,
        timeout: int,
        project_root: Path,
        model: str | None = None,
        catalog_skills: list[dict[str, str]] | None = None,
    ) -> TriggerOutcome:
        """Run a trigger query against isolated staged skills and return TriggerOutcome."""

    @abstractmethod
    def run_prompt(
        self,
        prompt: str,
        model: str | None = None,
        timeout: int = 300,
        cwd: Path | None = None,
        system_prompt: str | None = None,
        session_id: str | None = None,
        resume: bool = False,
        mcp_config: Path | None = None,
        skill_paths: list[Path] | None = None,
        disable_tools: bool = False,
    ) -> TurnOutcome:
        """Run a full prompt/turn and return normalized TurnOutcome."""


def _run_version_check(
    binary_path: str,
    args: list[str] | None = None,
    timeout: float = 3.0,
) -> str | None:
    """Run `<binary> --version` with a strict timeout; return version string or None."""
    cmd = [binary_path, *(args or ["--version"])]
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
        output = (res.stdout or res.stderr or "").strip()
        if output:
            return output.splitlines()[0].strip()
    except (subprocess.TimeoutExpired, OSError):
        return None
    return None


def _file_has_nonempty_content(path: Path) -> bool:
    """Check if a credential file exists and contains non-whitespace content."""
    try:
        if not path.is_file():
            return False
        return bool(path.read_text(encoding="utf-8", errors="ignore").strip())
    except OSError:
        return False


def _merge_catalog_skills(
    skill_name: str,
    skill_description: str,
    catalog_skills: list[dict[str, str]] | None,
) -> list[dict[str, str]]:
    """Build deduplicated list of skills with target skill taking precedence."""
    merged: list[dict[str, str]] = []
    seen: set[str] = set()
    if skill_name:
        merged.append({"name": skill_name, "description": skill_description})
        seen.add(skill_name)
    for item in catalog_skills or []:
        cname = str(item.get("name", "")).strip()
        if not cname or cname in seen:
            continue
        merged.append(
            {
                "name": cname,
                "description": str(item.get("description", "")),
            }
        )
        seen.add(cname)
    return merged


def _build_command_markdown(name: str, description: str) -> str:
    """Render a Claude command markdown file safely with block scalar YAML."""
    indented_desc = "\n  ".join((description or "").split("\n"))
    return (
        f"---\n"
        f"description: |\n"
        f"  {indented_desc}\n"
        f"---\n\n"
        f"# {name}\n\n"
        f"This skill handles: {description}\n"
    )


def _build_skill_markdown(name: str, description: str, body: str | None = None) -> str:
    """Render a SKILL.md file for isolated staging."""
    indented_desc = "\n  ".join((description or "").split("\n"))
    body_text = body or f"# {name}\n\nUse this skill when the user asks about: {description}\n"
    return (
        f"---\n"
        f"name: {name}\n"
        f"description: |\n"
        f"  {indented_desc}\n"
        f"---\n\n"
        f"{body_text}"
    )


def _match_staged_skill(
    text: str,
    staged_to_original: dict[str, str],
    *,
    allow_fallback: bool = True,
) -> str | None:
    """Match a staged skill/command identifier or path back to its original skill name."""
    if not text:
        return None
    for staged_name, orig_name in staged_to_original.items():
        if staged_name in text:
            return orig_name
    if allow_fallback:
        for orig_name in staged_to_original.values():
            if orig_name and re.search(rf"(?<![A-Za-z0-9_-]){re.escape(orig_name)}(?![A-Za-z0-9_-])", text):
                return orig_name
    return None


def _stage_full_skill_bundle(src_skill_dir: Path, dest_dir: Path) -> None:
    """Copy SKILL.md and all non-excluded bundle resources into dest_dir."""
    src_root = Path(src_skill_dir).resolve()
    bundle_files = iter_skill_bundle_files(src_root)
    dest_dir.mkdir(parents=True, exist_ok=True)
    if not bundle_files:
        skill_md = src_root / "SKILL.md"
        if skill_md.is_file():
            shutil.copy2(skill_md, dest_dir / "SKILL.md")
        return
    for src_file in bundle_files:
        rel = src_file.relative_to(src_root)
        target = dest_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, target)


def _parse_json_lines(raw_text: str) -> list[dict[str, Any]]:
    """Parse newline-delimited JSON objects, ignoring non-JSON lines."""
    events: list[dict[str, Any]] = []
    for line in (raw_text or "").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
            if isinstance(obj, dict):
                events.append(obj)
        except json.JSONDecodeError:
            continue
    return events


class ClaudeAdapter(HarnessAdapter):
    """Adapter for the local Claude Code CLI (`claude`)."""

    name = "claude"

    def __init__(
        self,
        subprocess_runner: Callable[..., Any] | None = None,
        binary: str = "claude",
    ) -> None:
        self.subprocess_runner = subprocess_runner
        self.binary = binary

    def probe(self) -> AdapterProbe:
        binary_path = shutil.which(self.binary)
        if not binary_path:
            return AdapterProbe(
                harness=self.name,
                available=False,
                authenticated=False,
                version=None,
                reason=f"'{self.binary}' CLI not found on PATH",
            )

        version = _run_version_check(binary_path, ["--version"], timeout=3.0)
        has_api_key = bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())
        creds_path = Path.home() / ".claude" / ".credentials.json"
        has_creds_file = _file_has_nonempty_content(creds_path)

        if has_api_key or has_creds_file:
            return AdapterProbe(
                harness=self.name,
                available=True,
                authenticated=True,
                version=version,
                reason="Claude CLI available and authenticated",
            )

        return AdapterProbe(
            harness=self.name,
            available=True,
            authenticated=False,
            version=version,
            reason="Claude CLI found but not authenticated (no ANTHROPIC_API_KEY or ~/.claude/.credentials.json)",
        )

    @staticmethod
    def _extract_claude_trigger_error(
        events: list[dict[str, Any]],
        returncode: int,
        stderr: str,
        triggered_skill: str | None,
        *,
        timed_out: bool = False,
    ) -> str | None:
        if triggered_skill is not None:
            return None
        for ev in events:
            if ev.get("type") == "result" and (ev.get("is_error") or ev.get("subtype") == "error"):
                err_msg = str(ev.get("result") or ev.get("error") or "claude returned error").strip()
                return err_msg
        if timed_out:
            detail = f": {stderr.strip()}" if stderr and stderr.strip() else ""
            return f"claude -p timed out{detail}"
        if returncode != 0:
            return f"claude exited {returncode}: {stderr}".strip()
        return None

    def _run_streaming_process(
        self,
        cmd: list[str],
        cwd: Path,
        env: dict[str, str],
        timeout: int,
        staged_to_original: dict[str, str],
    ) -> TriggerOutcome:
        """Execute claude -p with streaming JSONL parsing and early trigger detection."""
        t0 = time.monotonic()
        if self.subprocess_runner is not None:
            res = self.subprocess_runner(cmd=cmd, cwd=str(cwd), env=env, timeout=timeout)
            stdout = res.stdout if hasattr(res, "stdout") else str(res)
            returncode = getattr(res, "returncode", 0)
            stderr = getattr(res, "stderr", "")
            events = _parse_json_lines(stdout)
            triggered_skill = self._extract_triggered_skill(events, staged_to_original)
            latency_ms = int((time.monotonic() - t0) * 1000)
            error = self._extract_claude_trigger_error(
                events, returncode, stderr, triggered_skill
            )
            return TriggerOutcome(
                triggered=triggered_skill is not None,
                triggered_skill=triggered_skill,
                raw_events=events,
                latency_ms=latency_ms,
                error=error,
            )

        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(cwd),
            env=env,
            stdin=subprocess.DEVNULL,
        )

        raw_events: list[dict[str, Any]] = []
        triggered_skill: str | None = None
        buffer = ""
        stderr_chunks: list[str] = []
        pending_tool_name: str | None = None
        accumulated_json = ""
        start_time = time.time()
        done = False
        timed_out = False

        try:
            watch_fds: list[Any] = []
            if process.stdout is not None:
                watch_fds.append(process.stdout)
            if process.stderr is not None:
                watch_fds.append(process.stderr)

            while not done and watch_fds:
                remaining_time = timeout - (time.time() - start_time)
                if remaining_time <= 0:
                    timed_out = True
                    break

                ready, _, _ = select.select(watch_fds, [], [], min(1.0, remaining_time))
                if not ready:
                    if process.poll() is not None:
                        break
                    continue

                for stream in ready:
                    chunk = os.read(stream.fileno(), 8192)
                    if not chunk:
                        if stream in watch_fds:
                            watch_fds.remove(stream)
                        continue
                    decoded = chunk.decode("utf-8", errors="replace")
                    if stream is process.stderr:
                        stderr_chunks.append(decoded)
                        continue
                    buffer += decoded

                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            event = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(event, dict):
                            continue
                        raw_events.append(event)

                        ev_type = event.get("type")
                        if ev_type == "stream_event":
                            se = event.get("event", {})
                            se_type = se.get("type", "")
                            if se_type == "content_block_start":
                                cb = se.get("content_block", {})
                                if cb.get("type") == "tool_use":
                                    tool_name = cb.get("name", "")
                                    if tool_name in ("Skill", "Read"):
                                        pending_tool_name = tool_name
                                        accumulated_json = ""
                                    else:
                                        done = True
                                        break
                            elif se_type == "content_block_delta" and pending_tool_name:
                                delta = se.get("delta", {})
                                if delta.get("type") == "input_json_delta":
                                    accumulated_json += delta.get("partial_json", "")
                                    matched = _match_staged_skill(
                                        accumulated_json,
                                        staged_to_original,
                                        allow_fallback=False,
                                    )
                                    if matched:
                                        triggered_skill = matched
                                        done = True
                                        break
                            elif se_type in ("content_block_stop", "message_stop"):
                                if pending_tool_name:
                                    allow_fb = (
                                        pending_tool_name == "Skill"
                                        or ".claude/commands/" in accumulated_json
                                        or ".claude/skills/" in accumulated_json
                                    )
                                    triggered_skill = _match_staged_skill(
                                        accumulated_json,
                                        staged_to_original,
                                        allow_fallback=allow_fb,
                                    )
                                    done = True
                                    break
                                if se_type == "message_stop":
                                    done = True
                                    break
                        elif ev_type == "assistant":
                            matched = self._extract_triggered_from_assistant(
                                event, staged_to_original
                            )
                            if matched is not None:
                                triggered_skill = matched
                                done = True
                                break
                        elif ev_type == "result":
                            done = True
                            break
                    if done:
                        break

            # Parse any leftover buffer if loop exited naturally
            if triggered_skill is None and buffer.strip():
                for event in _parse_json_lines(buffer):
                    raw_events.append(event)
                triggered_skill = self._extract_triggered_skill(raw_events, staged_to_original)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()

        if triggered_skill is None and process.stderr is not None:
            try:
                rem_err = process.stderr.read()
                if rem_err:
                    stderr_chunks.append(rem_err.decode("utf-8", errors="replace"))
            except OSError:
                pass

        returncode = process.returncode if process.returncode is not None else 0
        stderr_text = "".join(stderr_chunks)
        error = self._extract_claude_trigger_error(
            raw_events,
            returncode,
            stderr_text,
            triggered_skill,
            timed_out=timed_out and triggered_skill is None,
        )
        latency_ms = int((time.monotonic() - t0) * 1000)
        return TriggerOutcome(
            triggered=triggered_skill is not None,
            triggered_skill=triggered_skill,
            raw_events=raw_events,
            latency_ms=latency_ms,
            error=error,
        )

    @staticmethod
    def _extract_triggered_from_assistant(
        event: dict[str, Any], staged_to_original: dict[str, str]
    ) -> str | None:
        message = event.get("message", {})
        for content_item in message.get("content", []):
            if content_item.get("type") != "tool_use":
                continue
            tool_name = content_item.get("name", "")
            tool_input = content_item.get("input", {}) or {}
            if tool_name == "Skill":
                matched = _match_staged_skill(
                    str(tool_input.get("skill", "")),
                    staged_to_original,
                    allow_fallback=True,
                )
                if matched:
                    return matched
            elif tool_name == "Read":
                fp = str(tool_input.get("file_path", ""))
                allow_fb = ".claude/commands/" in fp or ".claude/skills/" in fp
                matched = _match_staged_skill(
                    fp, staged_to_original, allow_fallback=allow_fb
                )
                if matched:
                    return matched
        return None

    def _extract_triggered_skill(
        self, events: list[dict[str, Any]], staged_to_original: dict[str, str]
    ) -> str | None:
        pending_tool_name: str | None = None
        accumulated_json = ""
        for event in events:
            ev_type = event.get("type")
            if ev_type == "stream_event":
                se = event.get("event", {})
                se_type = se.get("type", "")
                if se_type == "content_block_start":
                    cb = se.get("content_block", {})
                    if cb.get("type") == "tool_use":
                        tool_name = cb.get("name", "")
                        if tool_name in ("Skill", "Read"):
                            pending_tool_name = tool_name
                            accumulated_json = ""
                        else:
                            pending_tool_name = None
                elif se_type == "content_block_delta" and pending_tool_name:
                    delta = se.get("delta", {})
                    if delta.get("type") == "input_json_delta":
                        accumulated_json += delta.get("partial_json", "")
                        matched = _match_staged_skill(
                            accumulated_json, staged_to_original, allow_fallback=False
                        )
                        if matched:
                            return matched
                elif se_type in ("content_block_stop", "message_stop"):
                    if pending_tool_name:
                        allow_fb = (
                            pending_tool_name == "Skill"
                            or ".claude/commands/" in accumulated_json
                            or ".claude/skills/" in accumulated_json
                        )
                        matched = _match_staged_skill(
                            accumulated_json, staged_to_original, allow_fallback=allow_fb
                        )
                        if matched:
                            return matched
                        pending_tool_name = None
            elif ev_type == "assistant":
                matched = self._extract_triggered_from_assistant(event, staged_to_original)
                if matched:
                    return matched
        return None

    def run_trigger_query(
        self,
        query: str,
        skill_name: str,
        skill_description: str,
        timeout: int,
        project_root: Path,
        model: str | None = None,
        catalog_skills: list[dict[str, str]] | None = None,
    ) -> TriggerOutcome:
        skills_to_stage = _merge_catalog_skills(skill_name, skill_description, catalog_skills)
        unique_id = uuid.uuid4().hex[:8]
        staged_to_original: dict[str, str] = {}

        with tempfile.TemporaryDirectory(prefix="skill_creator_claude_") as tmpdir_str:
            tmpdir = Path(tmpdir_str)
            commands_dir = tmpdir / ".claude" / "commands"
            commands_dir.mkdir(parents=True, exist_ok=True)

            for idx, item in enumerate(skills_to_stage):
                orig_name = item["name"]
                if orig_name == skill_name:
                    staged_name = f"{orig_name}-skill-{unique_id}"
                else:
                    staged_name = f"{orig_name}-cat-{idx}-{unique_id}"
                staged_to_original[staged_name] = orig_name
                cmd_file = commands_dir / f"{staged_name}.md"
                cmd_file.write_text(
                    _build_command_markdown(orig_name, item["description"]),
                    encoding="utf-8",
                )

            cmd = [
                self.binary,
                "-p",
                query,
                "--output-format",
                "stream-json",
                "--verbose",
                "--include-partial-messages",
            ]
            if model:
                cmd.extend(["--model", model])

            env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
            return self._run_streaming_process(
                cmd=cmd,
                cwd=tmpdir,
                env=env,
                timeout=timeout,
                staged_to_original=staged_to_original,
            )

    def run_prompt(
        self,
        prompt: str,
        model: str | None = None,
        timeout: int = 300,
        cwd: Path | None = None,
        system_prompt: str | None = None,
        session_id: str | None = None,
        resume: bool = False,
        mcp_config: Path | None = None,
        skill_paths: list[Path] | None = None,
        disable_tools: bool = False,
    ) -> TurnOutcome:
        t0 = time.monotonic()
        temp_ctx: tempfile.TemporaryDirectory[str] | None = None
        staged_skill_dirs: list[Path] = []
        created_dirs: list[Path] = []

        try:
            if cwd is None:
                temp_ctx = tempfile.TemporaryDirectory(prefix="skill_creator_claude_run_")
                effective_cwd = Path(temp_ctx.name)
            else:
                effective_cwd = Path(cwd)
                effective_cwd.mkdir(parents=True, exist_ok=True)

            if skill_paths:
                skills_root = effective_cwd / ".claude" / "skills"
                if not skills_root.exists():
                    skills_root.mkdir(parents=True, exist_ok=True)
                    created_dirs.append(skills_root)
                for sp in skill_paths:
                    sp = Path(sp)
                    if not (sp / "SKILL.md").exists():
                        continue
                    sname, _, _ = parse_skill_md(sp)
                    target_name = sname or sp.name
                    dest_dir = skills_root / target_name
                    if not dest_dir.exists():
                        _stage_full_skill_bundle(sp, dest_dir)
                        staged_skill_dirs.append(dest_dir)

            cmd = [
                self.binary,
                "-p",
                "--output-format",
                "stream-json",
                "--verbose",
            ]
            if model:
                cmd.extend(["--model", model])
            if system_prompt:
                cmd.extend(["--system-prompt", system_prompt])
            if mcp_config is not None:
                cmd.extend(["--mcp-config", str(mcp_config), "--strict-mcp-config"])
            if disable_tools:
                cmd.extend(["--tools", ""])
            if session_id:
                if resume:
                    cmd.extend(["--resume", session_id])
                else:
                    cmd.extend(["--session-id", session_id])
            else:
                cmd.append("--no-session-persistence")

            env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}

            if self.subprocess_runner is not None:
                res = self.subprocess_runner(
                    cmd=cmd,
                    input=prompt,
                    cwd=str(effective_cwd),
                    env=env,
                    timeout=timeout,
                )
                stdout = res.stdout if hasattr(res, "stdout") else str(res)
                stderr = getattr(res, "stderr", "")
                returncode = getattr(res, "returncode", 0)
            else:
                res = subprocess.run(
                    cmd,
                    input=prompt,
                    capture_output=True,
                    text=True,
                    cwd=str(effective_cwd),
                    env=env,
                    timeout=timeout,
                )
                stdout = res.stdout
                stderr = res.stderr
                returncode = res.returncode

            if returncode != 0:
                raise RuntimeError(
                    f"claude -p exited {returncode}\nstderr: {stderr}"
                )

            duration_ms = int((time.monotonic() - t0) * 1000)
            return self._parse_turn_output(stdout, default_duration_ms=duration_ms)
        finally:
            for sdir in staged_skill_dirs:
                shutil.rmtree(sdir, ignore_errors=True)
            for d in reversed(created_dirs):
                try:
                    if d.exists() and not any(d.iterdir()):
                        d.rmdir()
                except OSError:
                    pass
            if temp_ctx is not None:
                temp_ctx.cleanup()

    @staticmethod
    def _parse_turn_output(stdout: str, default_duration_ms: int) -> TurnOutcome:
        events = _parse_json_lines(stdout)
        if not events:
            # Handle plain text or single JSON object
            stripped = (stdout or "").strip()
            if stripped.startswith("{"):
                try:
                    obj = json.loads(stripped)
                    if isinstance(obj, dict):
                        events = [obj]
                except json.JSONDecodeError:
                    pass
            if not events:
                return TurnOutcome(
                    response_text=stripped,
                    duration_ms=default_duration_ms,
                )

        text_parts: list[str] = []
        result_text: str | None = None
        tool_calls: list[dict[str, Any]] = []
        triggered_skills: list[str] = []
        tokens = 0
        duration_ms = default_duration_ms
        session_id: str | None = None

        for ev in events:
            if not session_id and isinstance(ev.get("session_id"), str):
                session_id = ev["session_id"]
            ev_type = ev.get("type")
            if ev_type == "assistant":
                msg = ev.get("message", {})
                for item in msg.get("content", []):
                    ctype = item.get("type")
                    if ctype == "text":
                        txt = item.get("text", "")
                        if txt:
                            text_parts.append(txt)
                    elif ctype == "tool_use":
                        tname = item.get("name", "")
                        tinput = item.get("input", {}) or {}
                        tool_calls.append({"name": tname, "input": tinput})
                        if tname == "Skill":
                            sname = str(tinput.get("skill", "")).strip()
                            if sname and sname not in triggered_skills:
                                triggered_skills.append(sname)
                        elif tname == "Read":
                            fp = str(tinput.get("file_path", ""))
                            m = re.search(r"\.claude/(?:commands|skills)/([^/]+?)(?:\.md|/SKILL\.md)", fp)
                            if m and m.group(1) not in triggered_skills:
                                triggered_skills.append(m.group(1))
                usage = msg.get("usage", {})
                if isinstance(usage, dict):
                    turn_tokens = (
                        int(usage.get("input_tokens", 0) or 0)
                        + int(usage.get("cache_creation_input_tokens", 0) or 0)
                        + int(usage.get("cache_read_input_tokens", 0) or 0)
                        + int(usage.get("output_tokens", 0) or 0)
                    )
                    tokens = max(tokens, turn_tokens)
            elif ev_type == "result":
                if isinstance(ev.get("result"), str):
                    result_text = ev["result"]
                if isinstance(ev.get("duration_ms"), (int, float)):
                    duration_ms = int(ev["duration_ms"])
                usage = ev.get("usage", {})
                if isinstance(usage, dict):
                    total = usage.get("total_tokens")
                    if total is None:
                        total = (
                            int(usage.get("input_tokens", 0) or 0)
                            + int(usage.get("cache_creation_input_tokens", 0) or 0)
                            + int(usage.get("cache_read_input_tokens", 0) or 0)
                            + int(usage.get("output_tokens", 0) or 0)
                        )
                    tokens = max(tokens, int(total))

        response_text = "\n".join(text_parts).strip() if text_parts else (result_text or "")
        return TurnOutcome(
            response_text=response_text,
            tool_calls=tool_calls,
            triggered_skills=triggered_skills,
            tokens=tokens,
            duration_ms=duration_ms,
            session_id=session_id,
            raw_events=events,
        )


class AgyAdapter(HarnessAdapter):
    """Adapter for the local Antigravity CLI (`agy`)."""

    name = "agy"

    def __init__(
        self,
        subprocess_runner: Callable[..., Any] | None = None,
        binary: str = "agy",
    ) -> None:
        self.subprocess_runner = subprocess_runner
        self.binary = binary

    def probe(self) -> AdapterProbe:
        binary_path = shutil.which(self.binary)
        if not binary_path:
            return AdapterProbe(
                harness=self.name,
                available=False,
                authenticated=False,
                version=None,
                reason=f"'{self.binary}' CLI not found on PATH",
            )

        version = _run_version_check(binary_path, ["--version"], timeout=6.0)
        oauth_path = Path.home() / ".gemini" / "antigravity-cli" / "antigravity-oauth-token"
        has_oauth = _file_has_nonempty_content(oauth_path)
        has_api_key = bool(
            os.environ.get("ANTIGRAVITY_API_KEY", "").strip()
            or os.environ.get("GEMINI_API_KEY", "").strip()
            or os.environ.get("GOOGLE_API_KEY", "").strip()
        )

        if has_oauth or has_api_key:
            return AdapterProbe(
                harness=self.name,
                available=True,
                authenticated=True,
                version=version,
                reason="Antigravity CLI (agy) available and authenticated",
            )

        return AdapterProbe(
            harness=self.name,
            available=True,
            authenticated=False,
            version=version,
            reason=(
                "Antigravity CLI (agy) found but not authenticated "
                "(no ~/.gemini/antigravity-cli/antigravity-oauth-token or API key)"
            ),
        )

    def _run_streaming_trigger(
        self,
        cmd: list[str],
        cwd: Path,
        env: dict[str, str],
        timeout: int,
        known_skills: set[str],
    ) -> TriggerOutcome:
        """Execute `agy -p` with streaming NDJSON parsing and early trigger detection."""
        t0 = time.monotonic()
        if self.subprocess_runner is not None:
            res = self.subprocess_runner(cmd=cmd, cwd=str(cwd), env=env, timeout=timeout)
            stdout = res.stdout if hasattr(res, "stdout") else str(res)
            stderr = getattr(res, "stderr", "")
            returncode = getattr(res, "returncode", 0)
            events = _parse_json_lines(stdout)
            triggered_skill = self._extract_triggered_skill(events, known_skills)
            latency_ms = int((time.monotonic() - t0) * 1000)
            error = self._extract_trigger_error(events, returncode, stderr, triggered_skill)
            return TriggerOutcome(
                triggered=triggered_skill is not None,
                triggered_skill=triggered_skill,
                raw_events=events,
                latency_ms=latency_ms,
                error=error,
            )

        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(cwd),
            env=env,
            stdin=subprocess.DEVNULL,
        )

        raw_events: list[dict[str, Any]] = []
        triggered_skill: str | None = None
        buffer = ""
        stderr_chunks: list[str] = []
        start_time = time.time()
        done = False
        timed_out = False

        try:
            watch_fds: list[Any] = []
            if process.stdout is not None:
                watch_fds.append(process.stdout)
            if process.stderr is not None:
                watch_fds.append(process.stderr)

            while not done and watch_fds:
                remaining_time = timeout - (time.time() - start_time)
                if remaining_time <= 0:
                    timed_out = True
                    break

                ready, _, _ = select.select(watch_fds, [], [], min(1.0, remaining_time))
                if not ready:
                    if process.poll() is not None:
                        break
                    continue

                for stream in ready:
                    chunk = os.read(stream.fileno(), 8192)
                    if not chunk:
                        if stream in watch_fds:
                            watch_fds.remove(stream)
                        continue
                    decoded = chunk.decode("utf-8", errors="replace")
                    if stream is process.stderr:
                        stderr_chunks.append(decoded)
                        continue
                    buffer += decoded

                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            event = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(event, dict):
                            continue
                        raw_events.append(event)

                        matched = self._extract_triggered_skill([event], known_skills)
                        if matched is not None:
                            triggered_skill = matched
                            done = True
                            break
                        if event.get("event") == "result":
                            done = True
                            break
                    if done:
                        break

            if triggered_skill is None and buffer.strip():
                extra_events = _parse_json_lines(buffer)
                raw_events.extend(extra_events)
                triggered_skill = self._extract_triggered_skill(raw_events, known_skills)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()

        returncode = process.returncode if process.returncode is not None else 0
        if triggered_skill is None and process.stderr is not None:
            try:
                rem_err = process.stderr.read()
                if rem_err:
                    stderr_chunks.append(rem_err.decode("utf-8", errors="replace"))
            except OSError:
                pass
        stderr_text = "".join(stderr_chunks)

        error = self._extract_trigger_error(
            raw_events,
            returncode,
            stderr_text,
            triggered_skill,
            timed_out=timed_out and triggered_skill is None,
        )
        latency_ms = int((time.monotonic() - t0) * 1000)
        return TriggerOutcome(
            triggered=triggered_skill is not None,
            triggered_skill=triggered_skill,
            raw_events=raw_events,
            latency_ms=latency_ms,
            error=error,
        )

    @staticmethod
    def _extract_trigger_error(
        events: list[dict[str, Any]],
        returncode: int,
        stderr: str,
        triggered_skill: str | None,
        *,
        timed_out: bool = False,
    ) -> str | None:
        if triggered_skill is not None:
            return None
        for ev in events:
            if ev.get("event") == "result":
                res = ev.get("result") or {}
                if isinstance(res, dict) and res.get("status") == "ERROR":
                    err_msg = str(res.get("error") or "agy returned ERROR").strip()
                    return err_msg
        if timed_out:
            detail = f": {stderr.strip()}" if stderr and stderr.strip() else ""
            return f"agy -p timed out{detail}"
        if returncode != 0:
            return f"agy exited {returncode}: {stderr}".strip()
        return None

    def run_trigger_query(
        self,
        query: str,
        skill_name: str,
        skill_description: str,
        timeout: int,
        project_root: Path,
        model: str | None = None,
        catalog_skills: list[dict[str, str]] | None = None,
    ) -> TriggerOutcome:
        skills_to_stage = _merge_catalog_skills(skill_name, skill_description, catalog_skills)
        known_skills = {item["name"] for item in skills_to_stage if item.get("name")}

        with tempfile.TemporaryDirectory(prefix="skill_creator_agy_") as tmpdir_str:
            tmpdir = Path(tmpdir_str)
            skills_root = tmpdir / ".agents" / "skills"
            for item in skills_to_stage:
                sname = item["name"]
                sdir = skills_root / sname
                sdir.mkdir(parents=True, exist_ok=True)
                (sdir / "SKILL.md").write_text(
                    _build_skill_markdown(sname, item["description"]),
                    encoding="utf-8",
                )

            cmd = [
                self.binary,
                "-p",
                query,
                "--output-format",
                "stream-json",
            ]
            if model:
                cmd.extend(["--model", model])
            if timeout and timeout > 0:
                cmd.extend(["--print-timeout", f"{int(timeout)}s"])

            env = dict(os.environ)
            return self._run_streaming_trigger(
                cmd=cmd,
                cwd=tmpdir,
                env=env,
                timeout=timeout,
                known_skills=known_skills,
            )

    @staticmethod
    def _extract_triggered_skill(
        events: list[dict[str, Any]], known_skills: set[str]
    ) -> str | None:
        for ev in events:
            if ev.get("event") != "step_update":
                continue
            su = ev.get("step_update") or {}
            if not isinstance(su, dict) or su.get("step_type") != "tool":
                continue
            tool_info = su.get("tool_info") or {}
            if not isinstance(tool_info, dict):
                tool_info = {}
            tool_name = str(su.get("tool_name") or tool_info.get("name") or "")
            params = tool_info.get("parameters") or tool_info.get("input") or {}
            if not isinstance(params, dict):
                params = {}

            if tool_name in ("read_file", "view_file", "Read"):
                fp = str(
                    params.get("Path")
                    or params.get("AbsolutePath")
                    or params.get("file_path")
                    or params.get("path")
                    or ""
                )
                m = re.search(r"\.agents/skills/([^/]+)/SKILL\.md", fp)
                if m and m.group(1) in known_skills:
                    return m.group(1)
                if fp.endswith("SKILL.md"):
                    for known in known_skills:
                        if re.search(rf"(^|/){re.escape(known)}/SKILL\.md$", fp):
                            return known
            elif tool_name in ("activate_skill", "Skill", "skill"):
                candidate = str(params.get("name") or params.get("skill") or "").strip()
                if candidate in known_skills:
                    return candidate
                for known in known_skills:
                    if known and known in candidate:
                        return known
        return None

    def run_prompt(
        self,
        prompt: str,
        model: str | None = None,
        timeout: int = 300,
        cwd: Path | None = None,
        system_prompt: str | None = None,
        session_id: str | None = None,
        resume: bool = False,
        mcp_config: Path | None = None,
        skill_paths: list[Path] | None = None,
        disable_tools: bool = False,
    ) -> TurnOutcome:
        t0 = time.monotonic()
        temp_ctx: tempfile.TemporaryDirectory[str] | None = None
        staged_skill_dirs: list[Path] = []
        mcp_backup: tuple[Path, str | None] | None = None

        try:
            if cwd is None:
                temp_ctx = tempfile.TemporaryDirectory(prefix="skill_creator_agy_run_")
                effective_cwd = Path(temp_ctx.name)
            else:
                effective_cwd = Path(cwd)
                effective_cwd.mkdir(parents=True, exist_ok=True)

            if skill_paths:
                skills_root = effective_cwd / ".agents" / "skills"
                skills_root.mkdir(parents=True, exist_ok=True)
                for sp in skill_paths:
                    sp = Path(sp)
                    if not (sp / "SKILL.md").exists():
                        continue
                    sname, _, _ = parse_skill_md(sp)
                    target_name = sname or sp.name
                    dest_dir = skills_root / target_name
                    if not dest_dir.exists():
                        _stage_full_skill_bundle(sp, dest_dir)
                        staged_skill_dirs.append(dest_dir)

            if mcp_config is not None:
                mcp_data = json.loads(Path(mcp_config).read_text(encoding="utf-8"))
                mcp_servers = mcp_data.get("mcpServers", mcp_data)
                if isinstance(mcp_servers, dict):
                    agents_dir = effective_cwd / ".agents"
                    agents_dir.mkdir(parents=True, exist_ok=True)
                    mcp_file = agents_dir / "mcp_config.json"
                    existing_text = (
                        mcp_file.read_text(encoding="utf-8")
                        if mcp_file.exists()
                        else None
                    )
                    mcp_backup = (mcp_file, existing_text)
                    merged_cfg: dict[str, Any] = {}
                    if existing_text:
                        try:
                            loaded = json.loads(existing_text)
                            if isinstance(loaded, dict):
                                merged_cfg = loaded
                        except json.JSONDecodeError:
                            merged_cfg = {}
                    existing_servers = merged_cfg.get("mcpServers", {})
                    if not isinstance(existing_servers, dict):
                        existing_servers = {}
                    existing_servers.update(mcp_servers)
                    merged_cfg["mcpServers"] = existing_servers
                    mcp_file.write_text(
                        json.dumps(merged_cfg, indent=2), encoding="utf-8"
                    )

            effective_prompt = (
                f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
            )
            cmd = [
                self.binary,
                "-p",
                effective_prompt,
                "--output-format",
                "stream-json",
            ]
            if model:
                cmd.extend(["--model", model])
            if session_id and resume:
                cmd.extend(["--conversation", session_id])
            if timeout and timeout > 0:
                cmd.extend(["--print-timeout", f"{int(timeout)}s"])

            env = dict(os.environ)

            if self.subprocess_runner is not None:
                res = self.subprocess_runner(
                    cmd=cmd,
                    cwd=str(effective_cwd),
                    env=env,
                    timeout=timeout,
                )
                stdout = res.stdout if hasattr(res, "stdout") else str(res)
                stderr = getattr(res, "stderr", "")
                returncode = getattr(res, "returncode", 0)
            else:
                res = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    cwd=str(effective_cwd),
                    env=env,
                    timeout=timeout,
                    stdin=subprocess.DEVNULL,
                )
                stdout = res.stdout
                stderr = res.stderr
                returncode = res.returncode

            if returncode != 0:
                raise RuntimeError(
                    f"agy -p exited {returncode}\nstderr: {stderr}"
                )

            duration_ms = int((time.monotonic() - t0) * 1000)
            return self._parse_turn_output(stdout, default_duration_ms=duration_ms)
        finally:
            if mcp_backup is not None:
                mfile, orig = mcp_backup
                if orig is None:
                    if mfile.exists():
                        mfile.unlink()
                else:
                    mfile.write_text(orig, encoding="utf-8")
            for sdir in staged_skill_dirs:
                shutil.rmtree(sdir, ignore_errors=True)
            if temp_ctx is not None:
                temp_ctx.cleanup()

    @staticmethod
    def _parse_turn_output(stdout: str, default_duration_ms: int) -> TurnOutcome:
        events = _parse_json_lines(stdout)
        if not events:
            stripped = (stdout or "").strip()
            if stripped.startswith("{"):
                try:
                    obj = json.loads(stripped)
                    if isinstance(obj, dict):
                        if "response" in obj and "event" not in obj:
                            usage = obj.get("usage", {}) or {}
                            dur_sec = obj.get("duration_seconds")
                            dur_ms = (
                                int(round(float(dur_sec) * 1000))
                                if isinstance(dur_sec, (int, float))
                                else default_duration_ms
                            )
                            total_tok = usage.get("total_tokens")
                            if total_tok is None:
                                total_tok = int(usage.get("input_tokens", 0) or 0) + int(
                                    usage.get("output_tokens", 0) or 0
                                )
                            return TurnOutcome(
                                response_text=str(obj.get("response", "")),
                                tokens=int(total_tok or 0),
                                duration_ms=dur_ms,
                                session_id=obj.get("conversation_id"),
                                raw_events=[obj],
                            )
                        events = [obj]
                except json.JSONDecodeError:
                    pass
            if not events:
                return TurnOutcome(
                    response_text=stripped,
                    duration_ms=default_duration_ms,
                )

        text_parts: list[str] = []
        result_text: str | None = None
        result_status: str | None = None
        result_error: str | None = None
        tool_calls_ordered: list[dict[str, Any]] = []
        tool_index_map: dict[int, int] = {}
        triggered_skills: list[str] = []
        tokens = 0
        duration_ms = default_duration_ms
        session_id: str | None = None

        for ev in events:
            if not session_id and isinstance(ev.get("conversation_id"), str):
                session_id = ev["conversation_id"]
            ev_kind = ev.get("event")
            if ev_kind == "init":
                if isinstance(ev.get("conversation_id"), str):
                    session_id = ev["conversation_id"]
            elif ev_kind == "step_update":
                su = ev.get("step_update") or {}
                if not isinstance(su, dict):
                    continue
                if not session_id and isinstance(su.get("conversation_id"), str):
                    session_id = su["conversation_id"]
                step_type = su.get("step_type")
                if step_type == "agent_response":
                    td = su.get("text_delta", "")
                    if isinstance(td, str) and td:
                        text_parts.append(td)
                elif step_type == "tool":
                    tool_info = su.get("tool_info") or {}
                    if not isinstance(tool_info, dict):
                        tool_info = {}
                    tname = str(su.get("tool_name") or tool_info.get("name") or "")
                    params = tool_info.get("parameters") or tool_info.get("input") or {}
                    if not isinstance(params, dict):
                        params = {}
                    entry = {"name": tname, "input": params}
                    step_idx = su.get("step_index")
                    if isinstance(step_idx, int):
                        if step_idx in tool_index_map:
                            tool_calls_ordered[tool_index_map[step_idx]] = entry
                        else:
                            tool_index_map[step_idx] = len(tool_calls_ordered)
                            tool_calls_ordered.append(entry)
                    else:
                        tool_calls_ordered.append(entry)

                    if tname in ("read_file", "view_file", "Read"):
                        fp = str(
                            params.get("Path")
                            or params.get("AbsolutePath")
                            or params.get("file_path")
                            or params.get("path")
                            or ""
                        )
                        m = re.search(r"\.agents/skills/([^/]+)/SKILL\.md", fp)
                        if m and m.group(1) not in triggered_skills:
                            triggered_skills.append(m.group(1))
                    elif tname in ("activate_skill", "Skill", "skill"):
                        sname = str(params.get("name") or params.get("skill") or "").strip()
                        if sname and sname not in triggered_skills:
                            triggered_skills.append(sname)
            elif ev_kind == "result":
                res = ev.get("result") or {}
                if not isinstance(res, dict):
                    continue
                if isinstance(res.get("conversation_id"), str):
                    session_id = res["conversation_id"]
                if isinstance(res.get("status"), str):
                    result_status = res["status"]
                if isinstance(res.get("error"), str):
                    result_error = res["error"]
                if isinstance(res.get("response"), str):
                    result_text = res["response"]
                dur_sec = res.get("duration_seconds")
                if isinstance(dur_sec, (int, float)):
                    duration_ms = int(round(float(dur_sec) * 1000))
                usage = res.get("usage", {})
                if isinstance(usage, dict):
                    total = usage.get("total_tokens")
                    if total is None:
                        total = int(usage.get("input_tokens", 0) or 0) + int(
                            usage.get("output_tokens", 0) or 0
                        )
                    tokens = max(tokens, int(total or 0))

        response_text = "".join(text_parts).strip() if text_parts else (result_text or "")
        if result_status == "ERROR" and not response_text:
            raise RuntimeError(f"agy error: {result_error or 'unknown error'}")

        return TurnOutcome(
            response_text=response_text,
            tool_calls=tool_calls_ordered,
            triggered_skills=triggered_skills,
            tokens=tokens,
            duration_ms=duration_ms,
            session_id=session_id,
            raw_events=events,
        )


_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "for",
    "from", "help", "how", "i", "in", "into", "is", "it", "me", "my",
    "of", "on", "or", "out", "please", "should", "skill", "that", "the",
    "this", "to", "use", "using", "what", "when", "where", "which", "with",
    "would", "you", "your",
}


def _tokenize_for_matching(text: str) -> set[str]:
    """Extract normalized lexical tokens and simple stems for deterministic mock matching."""
    raw_tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    tokens: set[str] = set()
    for tok in raw_tokens:
        if tok in _STOPWORDS or len(tok) <= 1:
            continue
        tokens.add(tok)
        if len(tok) > 4 and tok.endswith("s"):
            tokens.add(tok[:-1])
        if len(tok) > 5 and tok.endswith("ing"):
            tokens.add(tok[:-3])
    return tokens


def _score_query_against_skill(query: str, skill_name: str, skill_description: str) -> float:
    """Compute a deterministic lexical overlap score between a query and a skill."""
    q_tokens = _tokenize_for_matching(query)
    if not q_tokens:
        return 0.0
    desc_tokens = _tokenize_for_matching(skill_description)
    name_tokens = _tokenize_for_matching(skill_name.replace("-", " "))
    skill_tokens = desc_tokens | name_tokens
    if not skill_tokens:
        return 0.0

    overlap = q_tokens & skill_tokens
    name_overlap = q_tokens & name_tokens
    # Weight overlap relative to query tokens plus bonus for matching skill name tokens
    base_score = len(overlap) / max(1, min(len(q_tokens), 6))
    name_bonus = 0.25 * len(name_overlap)
    return base_score + name_bonus


class MockAdapter(HarnessAdapter):
    """Deterministic zero-network adapter for fast tests and CI dry runs."""

    name = "mock"

    def __init__(self, mock_rules: dict[str, Any] | Path | str | None = None) -> None:
        self.mock_rules = self._load_rules(mock_rules)

    @staticmethod
    def _load_rules(mock_rules: dict[str, Any] | Path | str | None) -> dict[str, Any]:
        if isinstance(mock_rules, dict):
            return dict(mock_rules)
        if isinstance(mock_rules, (Path, str)) and str(mock_rules).strip():
            path = Path(mock_rules)
            if path.exists():
                loaded = json.loads(path.read_text(encoding="utf-8"))
                return loaded if isinstance(loaded, dict) else {}
            return {}
        env_path = os.environ.get("SKILL_CREATOR_MOCK_CONFIG", "").strip()
        if env_path and Path(env_path).exists():
            loaded = json.loads(Path(env_path).read_text(encoding="utf-8"))
            return loaded if isinstance(loaded, dict) else {}
        return {}

    def probe(self) -> AdapterProbe:
        return AdapterProbe(
            harness=self.name,
            available=True,
            authenticated=True,
            version="mock-1.0",
            reason="Mock adapter ready (deterministic offline mode)",
        )

    def _check_fail_on(self, key: str) -> str | None:
        fail_on = self.mock_rules.get("fail_on")
        if isinstance(fail_on, list):
            if key in fail_on:
                return f"MockAdapter configured failure for: {key}"
        elif isinstance(fail_on, dict):
            for pat, msg in fail_on.items():
                if pat in key:
                    return str(msg)
        elif isinstance(fail_on, str) and fail_on and fail_on in key:
            return f"MockAdapter configured failure matching: {fail_on}"
        return None

    def run_trigger_query(
        self,
        query: str,
        skill_name: str,
        skill_description: str,
        timeout: int,
        project_root: Path,
        model: str | None = None,
        catalog_skills: list[dict[str, str]] | None = None,
    ) -> TriggerOutcome:
        t0 = time.monotonic()
        fail_msg = self._check_fail_on(query)
        if fail_msg:
            return TriggerOutcome(
                triggered=False,
                triggered_skill=None,
                raw_events=[{"type": "mock_error", "message": fail_msg}],
                latency_ms=int((time.monotonic() - t0) * 1000),
                error=fail_msg,
            )

        trigger_map = self.mock_rules.get("trigger_map", {})
        if isinstance(trigger_map, dict):
            matched_val = None
            if query in trigger_map:
                matched_val = trigger_map[query]
            else:
                for k, v in trigger_map.items():
                    if k and k in query:
                        matched_val = v
                        break
            if query in trigger_map or matched_val is not None:
                if isinstance(matched_val, bool):
                    chosen = skill_name if matched_val else None
                elif matched_val is None:
                    chosen = None
                else:
                    chosen = str(matched_val)
                return TriggerOutcome(
                    triggered=chosen is not None,
                    triggered_skill=chosen,
                    raw_events=[
                        {
                            "type": "mock_trigger_map",
                            "query": query,
                            "triggered_skill": chosen,
                        }
                    ],
                    latency_ms=max(1, int((time.monotonic() - t0) * 1000)),
                )

        # Deterministic lexical scoring fallback
        candidates = _merge_catalog_skills(skill_name, skill_description, catalog_skills)
        scored: list[tuple[float, str]] = []
        for item in candidates:
            score = _score_query_against_skill(
                query, item["name"], item.get("description", "")
            )
            scored.append((score, item["name"]))
        scored.sort(key=lambda x: x[0], reverse=True)

        threshold = float(self.mock_rules.get("trigger_threshold", 0.3))
        chosen_skill: str | None = None
        if scored and scored[0][0] >= threshold:
            chosen_skill = scored[0][1]

        return TriggerOutcome(
            triggered=chosen_skill is not None,
            triggered_skill=chosen_skill,
            raw_events=[
                {
                    "type": "mock_lexical_match",
                    "query": query,
                    "scores": [{"skill": n, "score": round(s, 4)} for s, n in scored],
                    "triggered_skill": chosen_skill,
                }
            ],
            latency_ms=max(1, int((time.monotonic() - t0) * 1000)),
        )

    def run_prompt(
        self,
        prompt: str,
        model: str | None = None,
        timeout: int = 300,
        cwd: Path | None = None,
        system_prompt: str | None = None,
        session_id: str | None = None,
        resume: bool = False,
        mcp_config: Path | None = None,
        skill_paths: list[Path] | None = None,
        disable_tools: bool = False,
    ) -> TurnOutcome:
        fail_msg = self._check_fail_on(prompt)
        if fail_msg:
            raise RuntimeError(fail_msg)

        effective_session = session_id or f"mock-session-{uuid.uuid4().hex[:8]}"

        # 1. Check `turns` rule (either list of turn dicts or keyed by session/prompt)
        turns_rule = self.mock_rules.get("turns")
        spec: dict[str, Any] | None = None
        if isinstance(turns_rule, dict):
            if prompt in turns_rule and isinstance(turns_rule[prompt], dict):
                spec = turns_rule[prompt]
            elif effective_session in turns_rule and isinstance(
                turns_rule[effective_session], dict
            ):
                spec = turns_rule[effective_session]
        elif isinstance(turns_rule, list) and turns_rule:
            for item in turns_rule:
                if isinstance(item, dict) and item.get("prompt") == prompt:
                    spec = item
                    break

        # 2. Check `responses` rule (exact match, substring match, or default)
        if spec is None:
            responses = self.mock_rules.get("responses", {})
            if isinstance(responses, dict):
                raw_spec = responses.get(prompt)
                if raw_spec is None:
                    for key, val in responses.items():
                        if key and key != "default" and key in prompt:
                            raw_spec = val
                            break
                if raw_spec is None and "default" in responses:
                    raw_spec = responses["default"]
                if isinstance(raw_spec, str):
                    spec = {"response_text": raw_spec}
                elif isinstance(raw_spec, dict):
                    spec = dict(raw_spec)

        # 3. Fallback deterministic response
        if spec is None:
            global_tool_calls = self.mock_rules.get("tool_calls", [])
            skill_names = []
            for sp in skill_paths or []:
                sp = Path(sp)
                if (sp / "SKILL.md").exists():
                    sname, _, _ = parse_skill_md(sp)
                    if sname:
                        skill_names.append(sname)
            spec = {
                "response_text": f"Mock response for: {prompt[:200]}",
                "tool_calls": global_tool_calls if isinstance(global_tool_calls, list) else [],
                "triggered_skills": skill_names,
                "tokens": 50,
                "duration_ms": 10,
            }

        tool_calls = list(spec.get("tool_calls", []))
        # Materialize Write tool calls into cwd if cwd is provided so file_exists assertions work
        if cwd is not None:
            base_cwd = Path(cwd).resolve()
            for tc in tool_calls:
                if not isinstance(tc, dict):
                    continue
                if tc.get("name") in ("Write", "write_file"):
                    tinput = tc.get("input", {}) or {}
                    fp = tinput.get("file_path") or tinput.get("path")
                    content = tinput.get("content", "")
                    if fp:
                        target = Path(fp)
                        if not target.is_absolute():
                            target = base_cwd / target
                        resolved_target = target.resolve()
                        if not resolved_target.is_relative_to(base_cwd):
                            raise ValueError(f"MockAdapter refusing to write outside cwd: {fp}")
                        resolved_target.parent.mkdir(parents=True, exist_ok=True)
                        resolved_target.write_text(str(content), encoding="utf-8")

        response_text = str(
            spec.get("response_text", spec.get("text", spec.get("response", "")))
        )
        triggered_skills = list(spec.get("triggered_skills", []))
        tokens = int(spec.get("tokens", 50))
        duration_ms = int(spec.get("duration_ms", 10))
        return TurnOutcome(
            response_text=response_text,
            tool_calls=tool_calls,
            triggered_skills=triggered_skills,
            tokens=tokens,
            duration_ms=duration_ms,
            session_id=str(spec.get("session_id") or effective_session),
            raw_events=[{"type": "mock_turn", "prompt": prompt[:120], "spec": spec}],
        )


_ADAPTER_REGISTRY: dict[str, type[HarnessAdapter]] = {
    "claude": ClaudeAdapter,
    "agy": AgyAdapter,
    "mock": MockAdapter,
}


def register_adapter(name: str, cls: type[HarnessAdapter]) -> None:
    """Register a custom HarnessAdapter subclass under `name`."""
    if not issubclass(cls, HarnessAdapter):
        raise TypeError(f"{cls!r} must inherit from HarnessAdapter")
    key = name.strip().lower()
    if not key:
        raise ValueError("Adapter name cannot be empty")
    _ADAPTER_REGISTRY[key] = cls


def get_adapter(harness: str, **kwargs: Any) -> HarnessAdapter:
    """Instantiate a registered HarnessAdapter by harness name."""
    key = (harness or "").strip().lower()
    if key not in _ADAPTER_REGISTRY:
        available = ", ".join(sorted(_ADAPTER_REGISTRY))
        raise ValueError(f"Unknown harness '{harness}'. Available: {available}")
    cls = _ADAPTER_REGISTRY[key]
    if key == "mock":
        return cls(mock_rules=kwargs.get("mock_rules"))
    return cls(**{k: v for k, v in kwargs.items() if k != "mock_rules"})
