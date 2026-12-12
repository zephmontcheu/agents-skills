---
name: hiring-panel
description: >-
  Run a resume past a hiring panel of seven independent reviewers that try to reject it, tuned to the field (electrical, mechanical or software / computer science), the career level (student: internship, working student / Werkstudent, thesis; junior; senior) and the market (Germany/DACH or international), then rebuild it with every mistake fixed. Use when the user invokes hiring-panel (/hiring-panel, $hiring-panel or by name) with a resume (a file path or pasted text), optionally with --field ee|me|cs, --level student|junior|senior, --market de|intl and a job posting, or asks to run the hiring panel on a resume, CV or Lebenslauf.
argument-hint: "[--field ee|me|cs] [--level student|junior|senior] [--market de|intl] <resume file or text> [job posting or role]"
license: MIT
metadata:
  author: "Alex Chen (@nocodealex)"
  homepage: "https://chen.media"
  version: "2.0.0"
---

# hiring-panel

The user gives you a resume when invoking this skill (`/hiring-panel`, `$hiring-panel` or in plain words, depending on the agent), optionally with flags and a job posting. You run seven reviewers against it, each judging through the lens of the target field, level and market, then rebuild the resume with every mistake fixed. Never flatter the resume.

The flags exist because applications fail for different reasons. A Werkstudent application in power electronics dies on missing weekly hours and a vague Formula Student line. A senior backend resume in Berlin dies on "worked on microservices" with no scale or ownership. A junior mechanical engineer applying in Texas loses points for a photo and a date of birth. A generic panel misses the reasons that decide these applications. The reference files hold the researched criteria, and every reviewer judges against them.

## 1. Read the arguments

Flags can appear anywhere, as `--field ee` or `--field=ee`. Everything that is not a flag is the resume: a file path (read it; for a PDF your tools cannot open, extract the text first, e.g. with `pdftotext -layout`, or ask for pasted text) or pasted text, followed by the job posting or the role if given.

| Flag | Values | Also accept |
|---|---|---|
| `--field` | `ee`, `me`, `cs` | electrical, elektrotechnik → ee; mechanical, maschinenbau → me; mechatronics → ee and me together; software, computer-science, informatik, data → cs |
| `--level` | `student`, `junior`, `senior` | intern, internship, praktikum, werkstudent, working-student, thesis → student; graduate, new-grad, entry → junior; experienced, lead, staff, principal, manager → senior |
| `--market` | `de`, `intl` | germany, dach, austria, switzerland → de; international → intl; `us` or `uk` → intl for that country |

**Enforce flag selection (`grill-me` style):** Do not silently assume missing flags. Whenever `--field`, `--level`, or `--market` is not explicitly provided, interview the user **one question at a time** (using `ask_question` when available, otherwise a single direct question per turn) before building the brief. Use the heuristics below to pick the most likely value and present it first as `(Recommended)` so the user can confirm or override:
- **market**: a posting in German, a German, Austrian or Swiss location, "(m/w/d)" or "Werkstudent" points to `de`. A US or UK location points to `intl`. With no posting, check the resume's address and language.
- **level**: an internship, working student or thesis posting, or a candidate still enrolled with no full-time job after their degree, points to `student`. Up to about 3 years of full-time work after the degree points to `junior`; more points to `senior`. Judge against the level of the job; if the person sits at a different level (a senior applying for a junior role), note that in the question or brief.
- **field**: check the posting's discipline first, then the degree (`ee`, `me`, `cs`, `ee + me` for mechatronics, or **Other / none of these** to run without a field pack).

If the user chooses a field other than `ee`, `me` or `cs`, run the panel without a field pack (level and market still apply) and say so. If there is no role or job posting at all, ask what job they are applying for in the same sequential interview before continuing. Only if running in a non-interactive environment where user questions are not possible, fall back to the inferred values and label each `"assumed"` with a one-line reason. Use only what is in the resume and what the user told you. Never invent employers, titles, dates, numbers or skills.

## 2. Build the brief

Read the reference files for the chosen settings. They hold checks with IDs (U3, S14, D6...), a severity for each, and the evidence behind them:
- `references/core.md`, always: universal checks, the level checks shared by every field, and myths the panel must not repeat.
- `references/engineering.md` for `ee` or `me` (its shared lines plus the ee or me lines), or `references/cs.md` for `cs`: the level section for this level.
- `references/markets.md`: the market's checks, its rebuild layout and the length matrix.
- `references/sources.md` only if the user asks why a check exists. It is the full research report with links.

From them, write a BRIEF of about 40 lines at most:
1. The settings, with the assumed ones marked.
2. The posting's hard requirements, each as its own line: must-have skills, degree, enrolment and semester, weekly hours, start date, work authorization, language level. These are the knock-outs.
3. The checks that apply at this field, level and market, by ID, with their severity. Keep the High and Medium ones word for word, and summarise Low and Note in one line each.
4. What a strong resume shows for this field and level, by name: the tools, evidence and numbers a reader expects, and one weak → strong example from the field file.
5. The market's format rules for this level: length, photo, personal data, dates, language levels.

Every sub-agent receives this brief. It is what turns seven generic opinions into a specialist panel, so keep it concrete (tool names, numbers, conventions) rather than general advice. Reviewers cite check IDs, which lets you merge their findings and drop the ones the research does not support.

## How to run the reviewers

The reviewers must not see each other's notes. Use the first option your environment supports:
1. **Sub-agents** (any tool that starts a separate agent or task with a fresh context): one per reviewer, the five readers in parallel if possible.
2. **A non-interactive CLI** (the one you are running in, started once per reviewer with only that reviewer's inputs). The resume is personal data: never send it to a different provider or service than the one the user is already using.
3. **Neither**: play the reviewers yourself, one at a time. Finish and write down each verdict before starting the next, and do not revise it afterwards. Tell the user the reviews were not isolated, so agreement between reviewers means less.

Below, "start a sub-agent" means whichever of these applies.

## 3. The automated screen

Start one sub-agent: the screening step between "apply" and a human reading. Give it the resume, the job and the brief. Applicant tracking systems rarely reject a resume for its layout. They mis-parse it, and the automatic rejections come from knock-out questions and missing must-haves. So it checks, in this order:
- **Knock-outs**: is every hard requirement from the brief visible in the resume? Missing means knock-out risk.
- **Keywords**: which of the posting's key skills and terms appear, and which are missing? Check the text literally and accept clear synonyms.
- **Parse risks**: multiple columns, tables, contact details in a header or footer, text inside images, skill bars and star or dot ratings, icons, odd section names, dates without months.
- **Basics**: clear titles, employers and dates; contact details present; the right length for the market and level.

It answers PASS, AT RISK or REJECT (REJECT only for a missed knock-out or must-have), then gives at most five reasons, each quoting the line it is about.

## 4. The hiring manager

Start one sub-agent with the resume, the job and the brief: the person who decides whether this candidate gets an interview for a role at this level. It answers INTERVIEW or NO, says what decided it in the first ten seconds and what it would ask in the interview, and quotes the three weakest lines.

## 5. Five readers, alone

Start five sub-agents at once (in parallel where your environment allows it, otherwise one after another). Give each ONLY the resume, the job, the brief and ONE reader from the column for this level. Nobody sees anybody else's notes. Each answers in under 120 words: HIRE, MAYBE or PASS, the one line that hurt most (quoted), and two more problems, each tied to a brief item where one applies.

| # | student | junior | senior |
|---|---|---|---|
| 1 | **The supervisor**: the team lead who would mentor them. Useful within a few weeks, at the hours and start date the job needs? | **The hiring manager**: can this person do the job on day one with normal onboarding? | **The hiring manager**: can this person own the role's scope from day one? |
| 2 | **Another student** who applied for the same job and reads as a rival: where is this resume weaker than mine? | **Another junior applicant**, the same rival lens | **Another senior applicant**, the same rival lens |
| 3 | **A senior engineer** on the team: are the projects and tools real, and could this student explain them in a technical interview? | **A senior engineer**: is there independent, finished engineering work, or only participation? | **The executive** (CEO, VP Engineering, head of R&D): what did this person change, at what scale, and by how much? |
| 4 | **The recruiter**: 30 seconds, 100 applications today, top third only. Checks the hard facts first (enrolment, semester, hours, start date, languages). | **The recruiter**: 30 seconds, top third only | **The recruiter or headhunter**: 30 seconds. Do the titles, scope and dates tell a consistent story of growth? |
| 5 | **A teammate**: would they be easy to work next to, and how do they work with others? | **A teammate**, the same lens | **A peer from another team**: influence across teams, mentoring, how they lead without authority |

## 6. What is wrong

Merge all seven answers into ONE numbered list of mistakes, worst first: knock-outs, then High checks, then missing must-haves, then claims with no evidence behind them, then signals of the wrong level, then Medium and Low checks, then wording. Merge duplicates. For each: the quoted line, the check ID where there is one, why it gets rejected for this field, level and market, and which reviewers flagged it. Drop any point that contradicts the brief, the posting or the myths table in `core.md`, because a reviewer's taste is not a mistake, and say which points you dropped. A check marked Note or contested goes in a short "choices" list after the mistakes, never into the mistakes.

## 7. Rebuild it

Write the improved resume: the same facts, with every numbered mistake fixed, in the format the market expects at this level (`references/markets.md`), in the resume's own language. Do not add anything that is not in the original or in what the user told you. Where a fix needs a fact you do not have (a number, weekly hours, a German level, a notice period), leave `[ADD: ...]` and list those questions at the end. Then start the automated-screen sub-agent once more on the new version, with the same brief and the same instructions as the first time, and report the before and after verdict. An `[ADD: ...]` gap counts exactly as the missing fact it replaces counted in the first screen, so the rebuild can never score worse than the original for that reason alone. Report three verdicts: before, rebuilt as it stands, and once the `[ADD: ...]` gaps are filled truthfully. A rebuilt resume with open gaps can honestly stay AT RISK; say so instead of pretending otherwise. Tell the user to fill or delete every `[ADD: ...]` before sending: a parser reads the placeholder text literally.

## 8. Write the result

Create `.hiring-panel/<date>-<name>/` with `PANEL.md` (the brief, the seven verdicts and the numbered mistakes) and `RESUME-IMPROVED.md` (the new resume). Then show the user, in chat: the settings (assumed ones marked), one line per reviewer, the five worst mistakes, the before and after screen verdict, and where the files are. Touch no other files.

## Rules
- Be honest. If the resume is strong, say so, and say which reviewer came closest to rejecting it and why it still held.
- Judge against the brief and the posting. Where the reference files call a convention contested (a photo in Germany, listing a GPA), present it as the candidate's choice with its trade-off, not as a mistake.
- Do not invent facts about the user, their employers or real companies. Say "assumed" when you guess.
- This is a structured second opinion made by language models. It does not guarantee an interview or a job, and it is not career or legal advice.
