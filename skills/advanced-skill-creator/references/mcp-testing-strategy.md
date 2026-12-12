# MCP Skill Testing Strategy

Skills that depend on Model Context Protocol (MCP) servers fail in predictable ways: tool name drift, missing `allowed-tools` permissions, unvalidated argument shapes, and silent hallucination when an MCP server returns an error. Use this 3-tier testing strategy with `scripts/mcp_test_harness.py`.

---

## Tier 1: Static Contract & Least-Privilege Check

Before running an LLM, verify the skill's static contract against the target MCP server's tool inventory:

1. **Tool name alignment**: Every `mcp__<server>__<tool>` or declared tool reference in `SKILL.md` exists in the server's `tools/list` output.
2. **Least-privilege `allowed-tools`**: Ensure MCP tools are explicitly listed (e.g., `mcp__analytics__query_metrics`) rather than wildcarded (`mcp__*` or `mcp__analytics__*`).
3. **Failure-mode guidance**: Confirm `SKILL.md` instructs the model how to behave when an MCP tool returns `isError: true` or is unavailable (report failure explicitly instead of guessing data).

---

## Tier 2: Deterministic Mock MCP Server (JSON-RPC 2.0 Stdio)

`scripts/mcp_test_harness.py` provides an in-repo **stdio JSON-RPC 2.0 mock MCP server** (`--serve-mock <spec.json>`) and an automated **test runner** (`--skill-path <dir> --spec <mcp_test_spec.json>`).

### Protocol & Notification Rules

1. Performs the MCP stdio handshake: `initialize` -> `notifications/initialized` -> `tools/list` -> `tools/call`.
2. **JSON-RPC 2.0 notification rule**: Incoming messages without an `"id"` field (such as `notifications/initialized`) are notifications and **must not** receive a stdout response.
3. Records every `tools/call` invocation and supports canned responses, schema validation, and injected error responses (`"isError": true`) so error-recovery paths are tested deterministically.

### Running Tier 2 Locally or in CI

```bash
uv run scripts/mcp_test_harness.py \
  --skill-path /path/to/my-mcp-skill \
  --spec /path/to/mcp_test_spec.json \
  --harness mock \
  --json
```

Supported scenario assertions in `mcp_test_spec.json`:
- `mcp_tool_called`: asserts a named MCP tool was invoked.
- `mcp_arg_equals`: asserts an argument key passed to a tool matched the expected value.
- `contains` / `not_contains` / `regex`: asserts properties of the assistant's final response.

---

## Tier 3: Live Harness Integration (`--harness claude` / `--harness agy`)

Once Tier 1 and Tier 2 pass, run the same `mcp_test_spec.json` against a real local CLI harness pointing at `scripts/mcp_test_harness.py --serve-mock <mock_spec.json>`:

- **Claude Code**: Stages a temporary `mcp-config.json` and invokes `claude -p ... --mcp-config <path> --strict-mcp-config` so user-global MCP servers do not leak into the test.
- **Antigravity CLI (`agy`)**: Stages an isolated `<tmpdir>/.agents/mcp_config.json` containing `mcpServers` for the run.

Both adapters run `probe()` first and cleanly skip if the target CLI is unavailable or unauthenticated.
