# Agent Skills Portability & Modern `SKILL.md` Primitives

This guide distinguishes the open **`agentskills.io` (AAIF) portable standard** from **runtime-specific extensions** supported by modern multi-agent CLIs (such as Claude Code and Antigravity CLI (`agy`)).

---

## 1. Strict Portable (`agentskills.io`) vs Extended Runtime Fields

Use `uv run scripts/quick_validate.py <skill-dir> --mode strict` (or `--strict-portable`) when publishing a skill intended to run identically across any AAIF-compatible client. Use `--mode extended` (the default) when building skills that leverage runtime-specific orchestration primitives.

### Portable Frontmatter Fields (`PORTABLE_PROPERTIES`)

| Field | Required | Rules in Strict Mode |
|---|---|---|
| `name` | Yes | `1..64` chars, lowercase kebab-case `^[a-z0-9]+(-[a-z0-9]+)*$`, **must match** parent directory name |
| `description` | Yes | `1..1024` chars, non-empty, no `<` or `>` |
| `license` | No | Non-empty string (e.g., `Apache-2.0`, `MIT`) |
| `compatibility` | No | String, `<= 500` chars describing environment/tool requirements |
| `metadata` | No | YAML mapping of `string -> scalar` (`str`, `int`, `float`, `bool`) |
| `allowed-tools` | No (experimental) | Space-delimited string in strict mode (e.g., `"Read Grep Bash(git *)"`). YAML lists or commas are rejected in strict mode. |

### Runtime-Extended Fields (`EXTENDED_PROPERTIES`)

| Field | Type & Validation | Purpose & Guidance |
|---|---|---|
| `context` | `"fork"` | Runs the skill inside an isolated subagent context window. Pair with `agent` / `background`. |
| `agent` | Non-empty `str` | Target subagent profile (e.g., `"Explore"`, `"Plan"`, `"general-purpose"`, or custom agent name). Warns if `context: fork` is omitted. |
| `background` | Native YAML `bool` | Runs forked subagent in the background. Warns if `context: fork` is omitted. |
| `paths` | `str` (comma-separated) or `list[str]` | Scopes auto-activation to matching file globs (e.g., `["src/**/*.ts", "tests/**"]`). |
| `disable-model-invocation` | Native YAML `bool` | Prevents the model from auto-invoking the skill; user must invoke explicitly (essential for deploy/delete/publish skills). |
| `user-invocable` | Native YAML `bool` | Controls slash-command visibility. Avoid setting both `disable-model-invocation: true` and `user-invocable: false` (unreachable). |
| `hooks` | Mapping (`PreToolUse`, `PostToolUse`, `Stop`) | Attaches local deterministic lifecycle hooks while the skill runs. |
| `model` | Non-empty `str` | Optional runtime model override. |
| `effort` | `"low" \| "medium" \| "high" \| "xhigh" \| "max"` | Reasoning effort hint. |
| `argument-hint` | `str` | Interactive argument hint shown in UI slash menus. |

---

## 2. Dynamic Context Injection

Runtime harnesses supporting preprocessing evaluate live `` !`command` `` expressions in `SKILL.md` before sending the prompt to the model.

- **Portability impact**: Live `` !`command` `` expressions are **rejected in `--mode strict`**. Documented examples inside fenced code blocks (` ``` ` / `~~~`), HTML comments, or escaped `\!` are ignored by the validator.
- **Least-privilege pairing**: Always pair live `` !`command` `` expressions with tightly scoped `allowed-tools` (e.g., `Bash(git status)` or `Bash(git diff *)`), and restrict injected commands to read-only inspection.

Example (extended skill):

```markdown
---
name: pr-reviewer
description: Review pull request diffs for bugs and missing tests.
context: fork
agent: Explore
allowed-tools: Read Grep Glob Bash(git diff *) Bash(git status)
paths:
  - "src/**"
  - "tests/**"
---
```

---

## 3. Local Lifecycle `hooks` Schema

Supported hook events: `PreToolUse`, `PostToolUse`, `Stop`.

```yaml
hooks:
  PreToolUse:
    - matcher: "Bash"
      once: false
      hooks:
        - type: command
          command: "python3 scripts/check_cmd.py"
          timeout: 10
          statusMessage: "Checking command safety"
```

Supported hook handler types:
- `command`: requires non-empty `command` string.
- `http`: requires non-empty `url` string.
- `prompt` / `agent`: requires non-empty `prompt` string.

---

## 4. Harness Discovery & Portability Checklist

| Harness | Discovery Location | Invocation & Notes |
|---|---|---|
| Claude Code | `.claude/skills/` or `.claude/commands/` | Supports all `EXTENDED_PROPERTIES` and `` !`cmd` `` |
| Antigravity CLI (`agy`) | `.agents/skills/<name>/SKILL.md` | Supports portable `agentskills.io` frontmatter + `read_file` skill activation |

**Migration from Extended to Strict Portable (`agentskills.io`)**:
1. Replace `hooks` / `context: fork` / `paths` with explicit procedural instructions or move deterministic checks into bundled `scripts/` invoked cleanly by the model.
2. Convert `allowed-tools` YAML lists into a single space-delimited string (`"Read Grep Bash(git *)"`).
3. Replace live `` !`cmd` `` preprocessing with explicit instructions telling the agent to run the read-only command via a scoped tool.
4. Ensure `name` matches the directory name exactly, then verify with:
   `uv run scripts/quick_validate.py <skill-dir> --strict-portable --json`
