#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""JSON-RPC 2.0 stdio Mock MCP server and MCP skill test harness."""

from __future__ import annotations

import argparse
import json
import re
import select
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.adapters import TurnOutcome, get_adapter  # noqa: E402
from scripts.utils import (  # noqa: E402
    iter_markdown_segments,
    load_frontmatter_and_body,
    parse_allowed_tools,
)

_MCP_TOOL_REF_RE = re.compile(r"\bmcp__([A-Za-z0-9_-]+)__([A-Za-z0-9_*-]+)")


def _load_mock_server_spec(spec_path: Path) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    """Load server_name, tools list, and canned responses from a spec JSON file."""
    data = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Mock spec must be a JSON object: {spec_path}")

    server_name = str(data.get("server_name") or "mock-mcp")
    mock_cfg = data.get("mock_server") if isinstance(data.get("mock_server"), dict) else data
    tools = mock_cfg.get("tools", [])
    if not isinstance(tools, list):
        tools = []
    responses = mock_cfg.get("responses", {})
    if not isinstance(responses, dict):
        responses = {}
    return server_name, tools, responses


def _write_jsonrpc_message(payload: Any, *, framed: bool) -> None:
    """Write a JSON-RPC 2.0 response either newline-delimited or Content-Length framed."""
    encoded = json.dumps(payload).encode("utf-8")
    if framed:
        header = f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii")
        sys.stdout.buffer.write(header + encoded)
    else:
        sys.stdout.buffer.write(encoded + b"\n")
    sys.stdout.buffer.flush()


def _read_jsonrpc_message(stream: Any) -> tuple[str | None, bool]:
    """Read one JSON-RPC message from binary stdin (supports NDJSON and Content-Length)."""
    while True:
        line = stream.readline()
        if not line:
            return None, False
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.lower().startswith(b"content-length:"):
            try:
                length = int(stripped.split(b":", 1)[1].strip())
            except ValueError:
                return "", True
            # Consume remaining headers until empty line
            while True:
                hdr = stream.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stream.read(length)
            return body.decode("utf-8", errors="replace"), True

        return stripped.decode("utf-8", errors="replace"), False


def _handle_jsonrpc_request(
    msg: dict[str, Any],
    server_name: str,
    tools_list: list[dict[str, Any]],
    tools_by_name: dict[str, dict[str, Any]],
    responses: dict[str, Any],
    call_log_path: Path | None = None,
) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 message.

    CRITICAL JSON-RPC 2.0 rule: messages lacking an 'id' field are notifications
    and MUST NOT produce any response.
    """
    if "id" not in msg:
        # Notification (e.g. notifications/initialized, notifications/cancelled)
        return None

    req_id = msg.get("id")
    method = str(msg.get("method") or "")
    params = msg.get("params")
    if not isinstance(params, dict):
        params = {}

    if method == "initialize":
        proto_ver = str(params.get("protocolVersion") or "2024-11-05")
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": proto_ver,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": server_name, "version": "1.0.0"},
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"tools": tools_list},
        }

    if method == "tools/call":
        tool_name = str(params.get("name") or "")
        arguments = params.get("arguments")
        if not isinstance(arguments, dict):
            arguments = {}

        if tool_name not in tools_by_name:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32602,
                    "message": f"Unknown tool: {tool_name}",
                },
            }

        if call_log_path is not None:
            call_log_path.parent.mkdir(parents=True, exist_ok=True)
            with call_log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"tool": tool_name, "arguments": arguments}) + "\n")
                fh.flush()

        canned = responses.get(tool_name)
        if isinstance(canned, dict):
            result = {
                "isError": bool(canned.get("isError", False)),
                "content": list(canned.get("content", [])),
            }
        else:
            result = {
                "isError": False,
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(
                            {"ok": True, "tool": tool_name, "arguments": arguments}
                        ),
                    }
                ],
            }
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": result,
        }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {
            "code": -32601,
            "message": f"Method not found: {method}",
        },
    }


def serve_mock_mcp_stdio(
    spec_path: Path,
    call_log_path: Path | None = None,
) -> int:
    """Run a JSON-RPC 2.0 stdio mock MCP server until stdin EOF."""
    server_name, tools_list, responses = _load_mock_server_spec(spec_path)
    tools_by_name = {
        str(t["name"]): t for t in tools_list if isinstance(t, dict) and t.get("name")
    }

    while True:
        raw_text, framed = _read_jsonrpc_message(sys.stdin.buffer)
        if raw_text is None:
            break
        if not raw_text.strip():
            continue

        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            _write_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                },
                framed=framed,
            )
            continue

        if isinstance(parsed, list):
            batch_resps: list[dict[str, Any]] = []
            for item in parsed:
                if isinstance(item, dict):
                    resp = _handle_jsonrpc_request(
                        item,
                        server_name,
                        tools_list,
                        tools_by_name,
                        responses,
                        call_log_path,
                    )
                    if resp is not None:
                        batch_resps.append(resp)
            if batch_resps:
                _write_jsonrpc_message(batch_resps, framed=framed)
        elif isinstance(parsed, dict):
            resp = _handle_jsonrpc_request(
                parsed,
                server_name,
                tools_list,
                tools_by_name,
                responses,
                call_log_path,
            )
            if resp is not None:
                _write_jsonrpc_message(resp, framed=framed)
        else:
            _write_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": "Invalid Request"},
                },
                framed=framed,
            )
    return 0


def _build_sample_arguments(input_schema: dict[str, Any] | None) -> dict[str, Any]:
    """Synthesize minimal valid arguments from a tool's JSON Schema."""
    if not isinstance(input_schema, dict):
        return {}
    props = input_schema.get("properties")
    if not isinstance(props, dict):
        return {}
    sample: dict[str, Any] = {}
    for key, prop_schema in props.items():
        if not isinstance(prop_schema, dict):
            continue
        ptype = prop_schema.get("type")
        if ptype == "integer":
            sample[key] = 1
        elif ptype == "number":
            sample[key] = 1.0
        elif ptype == "boolean":
            sample[key] = True
        elif ptype == "array":
            sample[key] = []
        elif ptype == "object":
            sample[key] = {}
        else:
            sample[key] = "test"
    return sample


def _read_jsonrpc_response(proc: subprocess.Popen[bytes], timeout: float) -> dict[str, Any]:
    """Read one JSON-RPC response (NDJSON or Content-Length framed) from proc.stdout."""
    if proc.stdout is None:
        raise RuntimeError("Server stdout pipe unavailable")
    fd = proc.stdout.fileno()
    ready, _, _ = select.select([fd], [], [], timeout)
    if not ready:
        raise TimeoutError(f"Timed out after {timeout}s waiting for MCP server response")
    line = proc.stdout.readline()
    if not line:
        stderr_txt = ""
        if proc.stderr is not None:
            stderr_txt = proc.stderr.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"MCP server closed stdout unexpectedly. stderr: {stderr_txt}")

    decoded = line.decode("utf-8", errors="replace")
    if decoded.lower().startswith("content-length:"):
        content_length = int(decoded.split(":", 1)[1].strip())
        while True:
            ready, _, _ = select.select([fd], [], [], timeout)
            if not ready:
                raise TimeoutError(f"Timed out after {timeout}s reading MCP headers")
            hdr = proc.stdout.readline()
            if not hdr or hdr in (b"\r\n", b"\n"):
                break
            hdr_txt = hdr.decode("utf-8", errors="replace")
            if hdr_txt.lower().startswith("content-length:"):
                content_length = int(hdr_txt.split(":", 1)[1].strip())
        buf = bytearray()
        deadline = time.monotonic() + timeout
        while len(buf) < content_length:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError(f"Timed out after {timeout}s reading MCP body")
            ready, _, _ = select.select([fd], [], [], rem)
            if not ready:
                raise TimeoutError(f"Timed out after {timeout}s reading MCP body")
            chunk = proc.stdout.read(content_length - len(buf))
            if not chunk:
                raise RuntimeError("MCP server closed stdout mid-frame")
            buf.extend(chunk)
        return json.loads(buf.decode("utf-8"))

    return json.loads(decoded)


def run_protocol_check(
    server_cmd: list[str],
    timeout: float = 10.0,
    *,
    probe_first_tool: bool = False,
) -> dict[str, Any]:
    """Spawn MCP server over real stdio and verify JSON-RPC 2.0 handshake & tools."""
    proc = subprocess.Popen(
        server_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    tools_exposed: list[str] = []
    try:
        if proc.stdin is None or proc.stdout is None:
            raise RuntimeError("Failed to open stdio pipes for MCP server")

        def send(msg: dict[str, Any]) -> None:
            proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
            proc.stdin.flush()

        # 1. initialize
        send(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "skill-creator-mcp-harness", "version": "1.0.0"},
                },
            }
        )
        init_resp = _read_jsonrpc_response(proc, timeout)
        if init_resp.get("id") != 1 or "result" not in init_resp:
            return {
                "passed": False,
                "tools_exposed": [],
                "error": f"Invalid initialize response: {init_resp}",
            }

        # 2. notifications/initialized (MUST NOT emit a stdout response)
        send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        fd = proc.stdout.fileno()
        spurious_ready, _, _ = select.select([fd], [], [], 0.15)
        if spurious_ready:
            unexpected = proc.stdout.readline().decode("utf-8", errors="replace").strip()
            return {
                "passed": False,
                "tools_exposed": [],
                "error": f"Server emitted unexpected response to notification: {unexpected}",
            }

        # 3. tools/list
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        list_resp = _read_jsonrpc_response(proc, timeout)
        if list_resp.get("id") != 2 or "result" not in list_resp:
            return {
                "passed": False,
                "tools_exposed": [],
                "error": f"Invalid tools/list response: {list_resp}",
            }

        tools_raw = list_resp.get("result", {}).get("tools", [])
        if not isinstance(tools_raw, list):
            return {
                "passed": False,
                "tools_exposed": [],
                "error": "tools/list result.tools is not a list",
            }
        tools_exposed = [
            str(t["name"]) for t in tools_raw if isinstance(t, dict) and t.get("name")
        ]

        # 4. tools/call on first declared tool (only safe on internal mock server)
        if probe_first_tool and tools_raw:
            first_tool = tools_raw[0]
            first_name = str(first_tool["name"])
            sample_args = _build_sample_arguments(first_tool.get("inputSchema"))
            send(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": first_name, "arguments": sample_args},
                }
            )
            call_resp = _read_jsonrpc_response(proc, timeout)
            if call_resp.get("id") != 3 or "result" not in call_resp:
                return {
                    "passed": False,
                    "tools_exposed": tools_exposed,
                    "error": f"Invalid tools/call response for '{first_name}': {call_resp}",
                }

        return {
            "passed": True,
            "tools_exposed": tools_exposed,
        }
    except Exception as exc:
        return {
            "passed": False,
            "tools_exposed": tools_exposed,
            "error": str(exc),
        }
    finally:
        if proc.stdin and not proc.stdin.closed:
            try:
                proc.stdin.close()
            except OSError:
                pass
        try:
            proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def run_static_contract_check(
    skill_path: Path,
    server_name: str,
    tools_exposed: list[str],
) -> dict[str, Any]:
    """Verify SKILL.md MCP tool references and allowed-tools against exposed server tools."""
    frontmatter, body, _ = load_frontmatter_and_body(skill_path)
    allowed_tokens = parse_allowed_tools(frontmatter.get("allowed-tools"))
    exposed_set = set(tools_exposed)

    excessive_wildcards: list[str] = []
    scoped_mcp_tokens: list[str] = []

    for tok in allowed_tokens:
        if tok in {"*", "mcp__*"} or (tok.startswith("mcp__") and tok.endswith("__*")):
            if tok not in excessive_wildcards:
                excessive_wildcards.append(tok)
        m = _MCP_TOOL_REF_RE.match(tok)
        if m:
            srv, tool = m.group(1), m.group(2)
            if tool == "*":
                if tok not in excessive_wildcards:
                    excessive_wildcards.append(tok)
            elif srv == server_name:
                scoped_mcp_tokens.append(tool)

    referenced_tools: list[str] = []
    missing_tools: list[str] = []

    def _record_ref(srv: str, tool: str, *, from_frontmatter: bool = False) -> None:
        if tool == "*":
            if from_frontmatter:
                ref = f"mcp__{srv}__*"
                if ref not in excessive_wildcards:
                    excessive_wildcards.append(ref)
            return
        if srv == server_name:
            if tool not in referenced_tools:
                referenced_tools.append(tool)
            if tool not in exposed_set and tool not in missing_tools:
                missing_tools.append(tool)
        elif from_frontmatter:
            qualified = f"mcp__{srv}__{tool}"
            if qualified not in referenced_tools:
                referenced_tools.append(qualified)
            if qualified not in missing_tools:
                missing_tools.append(qualified)

    for tok in allowed_tokens:
        m = _MCP_TOOL_REF_RE.match(tok)
        if m:
            _record_ref(m.group(1), m.group(2), from_frontmatter=True)

    fenced_lines: set[int] = set()
    for seg in iter_markdown_segments(body):
        if seg["kind"] == "fenced":
            start = seg["line"]
            span = seg["text"].count("\n") + 1
            fenced_lines.update(range(start, start + span))

    anti_pattern_re = re.compile(r"(?i)\b(?:never|do\s+not|don't|avoid|anti-pattern)\b")
    for idx, line in enumerate(body.replace("\r\n", "\n").split("\n"), start=1):
        if idx in fenced_lines:
            continue
        if anti_pattern_re.search(line):
            continue
        for m in _MCP_TOOL_REF_RE.finditer(line):
            _record_ref(m.group(1), m.group(2), from_frontmatter=(m.group(2) == "*"))

    missing_allowed_tools_scoping = bool(
        (referenced_tools or exposed_set)
        and not scoped_mcp_tokens
        and not excessive_wildcards
    )

    passed = (
        len(missing_tools) == 0
        and len(excessive_wildcards) == 0
        and not missing_allowed_tools_scoping
    )

    return {
        "passed": passed,
        "referenced_tools": referenced_tools,
        "missing_tools": missing_tools,
        "excessive_wildcards": excessive_wildcards,
        "missing_allowed_tools_scoping": missing_allowed_tools_scoping,
    }


_NON_MCP_TOOLS = {
    "Read",
    "read_file",
    "view_file",
    "Write",
    "write_to_file",
    "Edit",
    "replace_file_content",
    "multi_replace_file_content",
    "Bash",
    "run_command",
    "Grep",
    "grep_search",
    "Glob",
    "find_by_name",
    "Skill",
    "activate_skill",
    "list_dir",
}


def _normalize_tool_calls(
    raw_tool_calls: list[dict[str, Any]],
    server_name: str,
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    prefix = f"mcp__{server_name}__"
    for tc in raw_tool_calls:
        if not isinstance(tc, dict):
            continue
        raw_name = str(tc.get("name") or tc.get("tool") or "")
        args = tc.get("input", tc.get("arguments", {}))
        if not isinstance(args, dict):
            args = {}

        if raw_name == "call_mcp_tool":
            srv = str(args.get("ServerName") or "").strip()
            if srv and srv != server_name:
                continue
            short_name = str(args.get("ToolName") or "").strip()
            if not short_name:
                continue
            tool_args = args.get("Arguments", {})
            if not isinstance(tool_args, dict):
                tool_args = {}
            normalized.append(
                {
                    "tool": short_name,
                    "raw_tool": raw_name,
                    "arguments": tool_args,
                }
            )
            continue

        if raw_name.startswith(prefix):
            short_name = raw_name[len(prefix) :]
        elif raw_name.startswith("mcp__"):
            # Belongs to a different MCP server — ignore instead of stripping prefix
            continue
        elif raw_name in _NON_MCP_TOOLS or not raw_name:
            continue
        else:
            short_name = raw_name

        normalized.append(
            {
                "tool": short_name,
                "raw_tool": raw_name,
                "arguments": args,
            }
        )
    return normalized


def _traverse_key(data: dict[str, Any], key_path: str) -> tuple[bool, Any]:
    cur: Any = data
    for part in key_path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and 0 <= int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return False, None
    return True, cur


def _evaluate_mcp_assertion(
    assertion: dict[str, Any],
    outcome: TurnOutcome,
    normalized_calls: list[dict[str, Any]],
    server_name: str,
) -> dict[str, Any]:
    atype = str(assertion.get("type", "")).strip()
    text = outcome.response_text or ""

    def _matches_tool(tc: dict[str, Any], target: str) -> bool:
        return tc["tool"] == target or tc["raw_tool"] == target or tc["raw_tool"] == f"mcp__{server_name}__{target}"

    if atype == "mcp_tool_called":
        tool = str(assertion.get("tool", ""))
        passed = any(_matches_tool(tc, tool) for tc in normalized_calls)
        return {
            "text": f"MCP tool {tool!r} was called",
            "passed": passed,
            "evidence": f"MCP tool calls: {[tc['tool'] for tc in normalized_calls]}",
        }

    if atype == "mcp_tool_not_called":
        tool = str(assertion.get("tool", ""))
        passed = not any(_matches_tool(tc, tool) for tc in normalized_calls)
        return {
            "text": f"MCP tool {tool!r} was not called",
            "passed": passed,
            "evidence": f"MCP tool calls: {[tc['tool'] for tc in normalized_calls]}",
        }

    if atype == "mcp_arg_equals":
        tool = str(assertion.get("tool", ""))
        key = str(assertion.get("key", ""))
        expected = assertion.get("value")
        matching_calls = [tc for tc in normalized_calls if _matches_tool(tc, tool)]
        passed = False
        actual_vals: list[Any] = []
        for tc in matching_calls:
            found, actual = _traverse_key(tc["arguments"], key)
            if found:
                actual_vals.append(actual)
                if actual == expected:
                    passed = True
                    break
        return {
            "text": f"MCP tool {tool!r} arg {key!r} == {expected!r}",
            "passed": passed,
            "evidence": (
                f"Matched {key}={expected!r}"
                if passed
                else f"Calls to {tool!r} had {key} values {actual_vals} (calls={matching_calls})"
            ),
        }

    if atype == "contains":
        val = str(assertion.get("value", ""))
        passed = val in text
        return {
            "text": f"Response contains {val!r}",
            "passed": passed,
            "evidence": f"Found {val!r}" if passed else f"{val!r} not found in {text[:120]!r}",
        }

    if atype == "not_contains":
        val = str(assertion.get("value", ""))
        passed = val not in text
        return {
            "text": f"Response does not contain {val!r}",
            "passed": passed,
            "evidence": f"{val!r} absent" if passed else f"Unexpectedly found {val!r}",
        }

    if atype == "contains_any":
        values = [str(v) for v in assertion.get("values", [])]
        matched = [v for v in values if v.lower() in text.lower()]
        passed = len(matched) > 0
        return {
            "text": f"Response contains any of {values}",
            "passed": passed,
            "evidence": f"Matched {matched}" if passed else f"None of {values} found",
        }

    if atype == "regex":
        pattern = str(assertion.get("pattern", assertion.get("value", "")))
        try:
            m = re.search(pattern, text)
            passed = m is not None
            evidence = f"Matched {m.group(0)!r}" if m else f"Regex {pattern!r} did not match"
        except re.error as exc:
            passed = False
            evidence = f"Invalid regex {pattern!r}: {exc}"
        return {
            "text": f"Response matches regex {pattern!r}",
            "passed": passed,
            "evidence": evidence,
        }

    return {
        "text": f"Unknown assertion type {atype!r}",
        "passed": False,
        "evidence": f"Unsupported assertion type: {atype!r}",
    }


def run_mcp_test_suite(
    skill_path: Path,
    spec_path: Path,
    harness: str = "mock",
    model: str | None = None,
    mock_config: Path | str | None = None,
    timeout: int = 60,
    adapter: Any | None = None,
) -> dict[str, Any]:
    """Run Tier 1 static contract, Tier 2 stdio protocol check, and scenario assertions."""
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict):
        raise ValueError(f"MCP test spec must be a JSON object: {spec_path}")

    server_name = str(spec.get("server_name") or "mock-mcp")
    frontmatter, _, _ = load_frontmatter_and_body(skill_path)
    skill_name = str(frontmatter.get("name") or skill_path.name)

    with tempfile.TemporaryDirectory(prefix="skill_creator_mcp_proto_") as proto_tmp:
        proto_dir = Path(proto_tmp)
        is_external_server = "server_command" in spec and isinstance(spec["server_command"], list)
        if is_external_server:
            server_cmd = [str(x) for x in spec["server_command"]]
        else:
            mock_spec_file = proto_dir / "mock_spec.json"
            mock_spec_file.write_text(json.dumps(spec), encoding="utf-8")
            server_cmd = [
                sys.executable,
                str(Path(__file__).resolve()),
                "--serve-mock",
                str(mock_spec_file),
            ]

        protocol_check = run_protocol_check(
            server_cmd,
            timeout=min(15.0, float(timeout)),
            probe_first_tool=not is_external_server,
        )

    tools_exposed = list(protocol_check.get("tools_exposed", []))
    static_contract_check = run_static_contract_check(
        skill_path=skill_path,
        server_name=server_name,
        tools_exposed=tools_exposed,
    )

    active_adapter = adapter or get_adapter(harness, mock_rules=mock_config)
    scenarios_spec = spec.get("scenarios", [])
    if not isinstance(scenarios_spec, list):
        scenarios_spec = []

    scenario_results: list[dict[str, Any]] = []
    for idx, scen in enumerate(scenarios_spec):
        scen_id = str(scen.get("id", f"mcp-{idx + 1}"))
        prompt = str(scen.get("prompt", ""))
        assertions_spec = scen.get("assertions", []) or []

        with tempfile.TemporaryDirectory(prefix=f"skill_creator_mcp_scen_{scen_id}_") as scen_tmp:
            cwd = Path(scen_tmp)
            call_log_file = cwd / "mcp_calls.jsonl"
            mcp_cfg_path: Path | None = None

            if active_adapter.name in {"claude", "agy"}:
                if "server_command" in spec and isinstance(spec["server_command"], list):
                    srv_entry: dict[str, Any] = {
                        "command": str(spec["server_command"][0]),
                        "args": [str(a) for a in spec["server_command"][1:]],
                    }
                else:
                    scen_mock_file = cwd / "mock_spec.json"
                    scen_mock_file.write_text(json.dumps(spec), encoding="utf-8")
                    srv_entry = {
                        "command": sys.executable,
                        "args": [
                            str(Path(__file__).resolve()),
                            "--serve-mock",
                            str(scen_mock_file),
                            "--call-log",
                            str(call_log_file),
                        ],
                    }
                mcp_cfg_path = cwd / "mcp_config.json"
                mcp_cfg_path.write_text(
                    json.dumps({"mcpServers": {server_name: srv_entry}}, indent=2),
                    encoding="utf-8",
                )

            run_error: str | None = None
            try:
                outcome = active_adapter.run_prompt(
                    prompt=prompt,
                    model=model,
                    timeout=timeout,
                    cwd=cwd,
                    mcp_config=mcp_cfg_path,
                    skill_paths=[skill_path],
                )
            except Exception as exc:
                outcome = TurnOutcome(response_text="")
                run_error = str(exc)

            normalized_calls: list[dict[str, Any]] = []
            if call_log_file.is_file():
                logged_raw: list[dict[str, Any]] = []
                for line in call_log_file.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                        if isinstance(obj, dict):
                            logged_raw.append(obj)
                    except json.JSONDecodeError:
                        continue
                if logged_raw:
                    normalized_calls = _normalize_tool_calls(logged_raw, server_name)
            if not normalized_calls:
                normalized_calls = _normalize_tool_calls(outcome.tool_calls, server_name)

        evaluated: list[dict[str, Any]] = []
        if run_error is not None:
            evaluated.append(
                {
                    "text": "Scenario execution succeeded",
                    "passed": False,
                    "evidence": run_error,
                }
            )
        for a_spec in assertions_spec:
            if isinstance(a_spec, dict):
                evaluated.append(
                    _evaluate_mcp_assertion(a_spec, outcome, normalized_calls, server_name)
                )

        scen_passed = (run_error is None) and all(a["passed"] for a in evaluated)
        scenario_results.append(
            {
                "id": scen_id,
                "passed": scen_passed,
                "tool_calls": [
                    {"tool": tc["tool"], "arguments": tc["arguments"]}
                    for tc in normalized_calls
                ],
                "assertions": evaluated,
            }
        )

    total = len(scenario_results)
    passed_count = sum(1 for s in scenario_results if s["passed"])
    failed_count = total - passed_count

    return {
        "skill_name": skill_name,
        "server_name": server_name,
        "harness": active_adapter.name,
        "protocol_check": protocol_check,
        "static_contract_check": static_contract_check,
        "scenarios": scenario_results,
        "summary": {
            "total": total,
            "passed": passed_count,
            "failed": failed_count,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Mock MCP JSON-RPC 2.0 stdio server and MCP skill test runner"
    )
    parser.add_argument(
        "--serve-mock",
        default=None,
        help="Run as JSON-RPC 2.0 stdio mock MCP server using <mock_spec.json>",
    )
    parser.add_argument(
        "--call-log",
        default=None,
        help="Optional JSONL path to log tools/call invocations when serving mock MCP",
    )
    parser.add_argument("--skill-path", default=None, help="Path to skill directory")
    parser.add_argument("--spec", default=None, help="Path to mcp_test_spec.json")
    parser.add_argument(
        "--harness",
        choices=["mock", "claude", "agy"],
        default="mock",
        help="Harness adapter for scenario execution (default: mock)",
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
        default=60,
        help="Timeout per scenario in seconds (default: 60)",
    )
    parser.add_argument("--output", default=None, help="Optional output JSON file path")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output JSON report")
    args = parser.parse_args()

    if args.serve_mock:
        spec_path = Path(args.serve_mock)
        if not spec_path.is_file():
            print(f"Error: Mock spec file not found: {spec_path}", file=sys.stderr)
            sys.exit(1)
        log_path = Path(args.call_log) if args.call_log else None
        sys.exit(serve_mock_mcp_stdio(spec_path, call_log_path=log_path))

    if not args.skill_path or not args.spec:
        parser.error("Test runner mode requires --skill-path and --spec (unless --serve-mock is used)")

    skill_path = Path(args.skill_path)
    if not (skill_path / "SKILL.md").is_file():
        print(f"Error: SKILL.md not found at {skill_path}", file=sys.stderr)
        sys.exit(1)

    spec_path = Path(args.spec)
    if not spec_path.is_file():
        print(f"Error: MCP test spec file not found: {spec_path}", file=sys.stderr)
        sys.exit(1)

    adapter = get_adapter(args.harness, mock_rules=args.mock_config)
    probe = adapter.probe()
    if not probe.available or not probe.authenticated:
        print(
            f"Error: Harness '{args.harness}' is not ready: {probe.reason}",
            file=sys.stderr,
        )
        sys.exit(1)

    report = run_mcp_test_suite(
        skill_path=skill_path,
        spec_path=spec_path,
        harness=args.harness,
        model=args.model,
        mock_config=args.mock_config,
        timeout=args.timeout,
        adapter=adapter,
    )

    serialized = json.dumps(report, indent=2)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(serialized + "\n", encoding="utf-8")

    print(serialized)

    overall_passed = (
        report["protocol_check"]["passed"]
        and report["static_contract_check"]["passed"]
        and report["summary"]["failed"] == 0
    )
    sys.exit(0 if overall_passed else 1)


if __name__ == "__main__":
    main()
