# agents-skills

Skills that give any repository a shared foundation for AI coding agents: Claude Code, Codex, Cursor, Gemini CLI, Antigravity, Copilot, OpenCode, and others that read `AGENTS.md` and `.agents/`.

| Skill | What it does |
|---|---|
| [`project-agent-bootstrap`](skills/project-agent-bootstrap/SKILL.md) | Detects the stack (JS/TS, Python, Go, Rust, Java, C/C++, monorepos) and deploys `AGENTS.md`, `CLAUDE.md`, and `.agents/` rules, skills, and subagents: UI/UX browser testing for frontends, database-safety rules tailored to the ORM in use, wiki and knowledge-graph rules. Merges a legacy `.agent/` folder without losing anything. |
| [`wiki-init`](skills/wiki-init/SKILL.md) | Creates an LLM-maintained project wiki (Obsidian vault + [qmd](https://www.npmjs.com/package/@tobilu/qmd) search) with a schema every agent reads, a task/anomaly backlog, and a first ingest of the existing docs. |
| [`apprendre-un-concept`](skills/apprendre-un-concept/SKILL.md) | Interactive tutor (in French) to learn or revise any concept: diagnostic first, small steps, predict/compute/explain exercises, corrects misconceptions without giving in. Runs J+2/J+7 recall sessions with per-item spacing, gives technical terms in the exam's language, and has an authoring mode for static learning content (quizzes, recall cards, learning dashboards). Starts every session with a mandatory interview that offers the options (flags) for the learner to pick, opens with a short Notions glossary, has an adjustable scope (`--general` for the general concept, `--case` for the specific case, neither for the default), and checks the underlying concepts first (starts with the ones the learner says they don't get, gives one-line definitions for the rest), and builds interactive HTML pages in the background (`--visual`, `--carte`, `--rapide`, `--examen`…). Agent-agnostic: a frontier reasoning model tutors and verifies, a mid-tier model builds the pages. |
| [`hiring-panel`](skills/hiring-panel/SKILL.md) | Runs a resume past a panel of seven independent reviewers that try to reject it, tuned to the field (electrical, mechanical, software), the level (student, junior, senior) and the market (Germany/DACH or international), then rebuilds it with every mistake fixed. Flags: `--field`, `--level`, `--market`, plus an optional job posting. Derived from [hiring-panel-skill](https://github.com/alexyc9381/hiring-panel-skill) by Alex Chen (MIT). |
| [`planifier-taches`](skills/planifier-taches/SKILL.md) | Time blocking (in French): plans a day, a week or a deadline from a "second brain" task store into Google Calendar, protects private time, and writes nothing before you approve. Requires a `second-cerveau` MCP connector (not included) and a Google Calendar connector. |
| [`advanced-skill-creator`](skills/advanced-skill-creator/SKILL.md) | Create, validate (`agentskills.io` strict & extended runtime primitives), security-audit, benchmark, and package agent skills across Claude Code (`claude`) and Antigravity CLI (`agy`). Includes multi-skill routing/collision evals, multi-turn evals, JSON-RPC 2.0 MCP test harness, CI non-regression gate, and PEP 723 `uv run` scripts. Derived from Anthropic's [`skill-creator`](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/skill-creator/skills/skill-creator) (Apache-2.0). |
| [`system-architect`](skills/system-architect/SKILL.md) | Make proportional architecture decisions (Option A/B/C + 8 trade-off facets + ADRs), design system blueprints, and enforce build guardrails for Web/SaaS full-stack apps and AI/agent systems. Modes: `decide`, `blueprint`, `guard`; tiers: `mvp`, `growth`, `scale`; explanation levels: `--beginner`, `--medium`, `--expert`; plus `--interactive` (`--interactif`) step-by-step browser studio with live SVG schematics. Includes a stdlib-only CLI (`scan`, `adr-new`, `adr-check`, `boundary-check`), anchored Check IDs, and 3 isolated adversarial review lenses. |

## Install

With the [`skills`](https://github.com/vercel-labs/skills) CLI, which installs into the right folder for each agent:

```bash
npx skills add zephmontcheu/agents-skills                                # pick skills and agents interactively
npx skills add zephmontcheu/agents-skills --skill project-agent-bootstrap -g -a claude-code   # one skill, globally, for Claude Code
```

Or by hand: copy `skills/<name>/` into your agent's skills folder, for example `~/.claude/skills/` (Claude Code, global) or `<project>/.agents/skills/` (Codex, Cursor, Gemini CLI, Antigravity).

## Use

Ask your agent in plain words, for example:

- "Set up this repo for AI coding agents."
- "We have both a `.agent` and a `.agents` folder, clean it up without losing anything."
- "Create a wiki for this project."

`project-agent-bootstrap` inspects the repo, shows what it would install, scaffolds without overwriting existing files, fills in the project-specific parts of `AGENTS.md`/`CLAUDE.md` from the code, and verifies the result. Its CLI can also be run directly:

```bash
python3 skills/project-agent-bootstrap/scripts/bootstrap_cli.py inspect  --target path/to/repo
python3 skills/project-agent-bootstrap/scripts/bootstrap_cli.py scaffold --target path/to/repo --dry-run
```

## Requirements

- Python 3.9+ (standard library only) for the bootstrap CLI.
- Optional: [`qmd`](https://www.npmjs.com/package/@tobilu/qmd) for the wiki (`npm install -g @tobilu/qmd`), [`graphify`](https://pypi.org/project/graphifyy/) for the code graph (`uv tool install graphifyy`), and [`ui-ux-pro-max`](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) for design suggestions in frontend projects. Modules whose tool is missing stay off unless forced.

## Development

```bash
python3 tests/test_bootstrap_cli.py          # CLI self-check
python3 tests/test_arch_cli.py               # system-architect CLI self-check
python3 tests/test_interactive_wizard.py     # system-architect interactive wizard self-check
```

Behavioural test cases for the skill live in `skills/project-agent-bootstrap/evals/` (the `claude plugin eval` layout).

## License

MIT (see [`skills/advanced-skill-creator/LICENSE.txt`](skills/advanced-skill-creator/LICENSE.txt) for Apache-2.0 terms on `advanced-skill-creator`).
