# agents-skills

Nine skills for AI coding agents. They work with Claude Code, Codex, Cursor, Gemini CLI, Antigravity, Copilot, OpenCode, and other agents that read `SKILL.md` folders.

### Projects and code

| Skill | What it does |
|---|---|
| [`project-agent-bootstrap`](skills/project-agent-bootstrap/SKILL.md) | Sets up a repository for AI agents. It detects the stack (JS/TS, Python, Go, Rust, Java, C/C++, monorepos) and adds `AGENTS.md`, `CLAUDE.md`, and matching rules and skills in `.agents/`. Existing files are never overwritten, and an old `.agent/` folder can be merged in. |
| [`wiki-init`](skills/wiki-init/SKILL.md) | Creates a project wiki that agents keep up to date: an Obsidian vault with [`qmd`](https://www.npmjs.com/package/@tobilu/qmd) search, a backlog, and a first import of the existing docs. |
| [`system-architect`](skills/system-architect/SKILL.md) | Helps with architecture decisions for web, SaaS, and AI projects: compares options and writes the decision record (ADR), designs a blueprint sized to the project, or reviews a design, PR, or codebase. |
| [`advanced-skill-creator`](skills/advanced-skill-creator/SKILL.md) | Creates, checks, tests, and packages agent skills, with security audits and benchmarks on Claude Code and Antigravity CLI. |
| [`securiser-application`](skills/securiser-application/SKILL.md) | Secures an application, software or service with defense in depth across seven axes (perimeter/network, client/application, identity/access, code/supply chain, runtime/isolation, data/crypto, detection/resilience/governance) and per target (web, API, mobile, desktop, AI agents/MCP). Modes: audit, harden, design, review, plan. Flags: `--axe`, `--cible`, `--palier`, `--mode`, `--conformite` (CRA, NIS2, DORA, GDPR, PCI DSS…), `--referentiel` (OWASP, ASVS, MASVS…). In French. |
| [`tester-application`](skills/tester-application/SKILL.md) (in French) | Picks, justifies and implements the right tests for an app, SaaS or software: scans the codebase (stack, architecture, existing tests), says which test types fit and why, then guides their implementation by agents. Modes: scan, audit, diagnostic, implement, plan, review, design. Flags: `--mode`, `--type` (unit, integration, contract, e2e, performance, security, mutation, fuzzing…), `--cible`, `--phase`, `--stack`, `--conformite`. |

### Learning, work, and planning

| Skill | What it does |
|---|---|
| [`apprendre-un-concept`](skills/apprendre-un-concept/SKILL.md) (in French) | Tutor for any concept. It finds out what you already know, moves in small steps with exercises, corrects misconceptions, and runs recall sessions after 2 and 7 days. It can also build interactive pages, study sheets, and quizzes. |
| [`hiring-panel`](skills/hiring-panel/SKILL.md) | Seven independent reviewers try to reject your resume, then it is rebuilt with the mistakes fixed. Covers electrical, mechanical, and software roles, from student to senior, in Germany/DACH or internationally. |
| [`planifier-taches`](skills/planifier-taches/SKILL.md) (in French) | Plans your day, week, or a deadline in Google Calendar from your task store, around your private time. It writes nothing before you approve. |

## Install

With the [`skills`](https://github.com/vercel-labs/skills) CLI, which installs into the right folder for each agent:

```bash
npx skills add zephmontcheu/agents-skills                                              # choose skills and agents
npx skills add zephmontcheu/agents-skills --skill system-architect -g -a claude-code   # one skill, for all your projects, in Claude Code
```

Run the same command again to get the latest version.

Or by hand: copy `skills/<name>/` into your agent's skills folder, for example `~/.claude/skills/` (Claude Code, all projects) or `<project>/.agents/skills/` (Codex, Cursor, Gemini CLI, Antigravity).

## Use

Ask in plain words. The agent picks the skill from your request:

| Skill | Example | Options |
|---|---|---|
| `project-agent-bootstrap` | "Set up this repo for AI coding agents." | |
| `wiki-init` | "Create a wiki for this project." | |
| `system-architect` | "Should we split billing into its own service? Write an ADR." | `--mode decide\|blueprint\|guard`, `--tier mvp\|growth\|scale`, `--domain saas\|ai\|both`, `--level beginner\|medium\|expert`, `--interactive` |
| `advanced-skill-creator` | "Audit this skill and test whether it triggers correctly." | |
| `apprendre-un-concept` | « Explique-moi la transformée de Fourier, j'ai un exam lundi. » | `--visual`, `--carte`, `--general`, `--case`, `--rapide`, `--examen`, `--rappel`, `--fiche`, and more |
| `hiring-panel` | "Run the hiring panel on resume.pdf for this job posting." | `--field ee\|me\|cs`, `--level student\|junior\|senior`, `--market de\|intl` |
| `planifier-taches` | « Planifie ma semaine. » | |

Options are never required: the agent infers them, asks you, or uses a default.

### Command-line tools

Two skills include scripts you can also run yourself:

```bash
# project-agent-bootstrap: see what it found, then preview the changes
python3 skills/project-agent-bootstrap/scripts/bootstrap_cli.py inspect  --target path/to/repo
python3 skills/project-agent-bootstrap/scripts/bootstrap_cli.py scaffold --target path/to/repo --dry-run

# system-architect: find import cycles, domain leaks, and oversized files (JS/TS and Python)
python3 skills/system-architect/scripts/arch_cli.py boundary-check --target path/to/repo
python3 skills/system-architect/scripts/arch_cli.py boundary-check --target path/to/repo --changed-since origin/main   # only what a PR touches
```

`system-architect --interactive` opens a local page where you go through the decisions one by one. It runs on your machine only, and the link it prints contains a private access code.

## Requirements

| Skill | Needs |
|---|---|
| `project-agent-bootstrap` | Python 3.9+. Optional: `qmd`, [`graphify`](https://pypi.org/project/graphifyy/) (`uv tool install graphifyy`) for a code graph, and [`ui-ux-pro-max`](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) for frontend design suggestions. |
| `wiki-init` | [`qmd`](https://www.npmjs.com/package/@tobilu/qmd) (`npm install -g @tobilu/qmd`) |
| `system-architect` | Python 3.10+ |
| `advanced-skill-creator` | Python 3.10+ and [`uv`](https://docs.astral.sh/uv/). Benchmarks also need Claude Code (`claude`) or Antigravity CLI (`agy`). |
| `planifier-taches` | A Google Calendar connector and a `second-cerveau` MCP connector (not included) |
| `apprendre-un-concept`, `hiring-panel` | Nothing |

## Development

```bash
python3 tests/test_bootstrap_cli.py          # project-agent-bootstrap
python3 tests/test_arch_cli.py               # system-architect: command-line tool
python3 tests/test_interactive_wizard.py     # system-architect: interactive page
```

Tests of the agents' behaviour are in the `evals/` folder of each skill that has one. `project-agent-bootstrap`, `apprendre-un-concept`, and `hiring-panel` use the `claude plugin eval` layout.

## License

MIT, with two skills based on other people's work:

- `hiring-panel` is derived from [hiring-panel-skill](https://github.com/alexyc9381/hiring-panel-skill) by Alex Chen ([MIT](skills/hiring-panel/LICENSE)).
- `advanced-skill-creator` is derived from Anthropic's [`skill-creator`](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/skill-creator/skills/skill-creator) ([Apache-2.0](skills/advanced-skill-creator/LICENSE.txt)).
