# Markets: Germany/DACH (de) and international (intl)

`intl` covers two markets that disagree on length, the profile section and licences. Infer the US or the UK from the posting's location. When neither is clear, apply the US rules and name the UK difference where it matters.

## de: Germany, Austria, Switzerland

The baseline comes from the Bundesagentur für Arbeit's 2026 CV guide; where other German sources disagree, the check is marked contested and stays a Note.

| ID | Check | Passes when | Severity |
|---|---|---|---|
| D1 | Format and dates | Tabular, newest first; MM/YYYY–MM/YYYY on every entry. Year-only dates fail | High |
| D2 | Length | At most 2 pages. Seniors and contractors may add a one-page Projektliste after the CV. 3 pages only for long leadership careers | Medium |
| D3 | Photo | Absent: Note only ("optional; many traditional employers still expect one"). Present: should look professional. Contested | Note |
| D4 | Date of birth, signature, "Ort, Datum" | Absent: Note only. Contested | Note |
| D5 | Unneeded personal data | Marital status, religion, children: remove | Low |
| D6 | Languages | Own section, a CEFR level (A1–C2) per language, German level explicit for non-native speakers. Weigh it higher for engineering and Mittelstand employers than for English-first tech firms. "good", "fluent" without a level fail | High for non-native German speakers, else Medium |
| D7 | CV language | Matches the posting's language, or English where the posting is in English | Medium |
| D8 | Work authorization | Non-EU candidates: permit, Blue Card or student work-limit status stated somewhere in the application | Medium |
| D9 | Student availability | Working student: hours per week (at most 20 during the semester; more allowed in breaks) and start date. Internship: compulsory (Pflichtpraktikum, per the study regulations) or voluntary (freiwillig), duration and start date | High |
| D10 | Gaps | Gaps longer than about 3 months get a one-line label (Elternzeit, Weiterbildung, Auslandsaufenthalt) | Medium |
| D11 | Soft skills | Adjectives move to the cover letter or are replaced by evidence | Low |
| D12 | Spelling | One severity level higher than elsewhere: German recruiters rank flawless spelling above layout | High |
| D13 | Skill levels | Text levels are fine (a 3- or 5-step scale, CEFR, Grundkenntnisse / gute Kenntnisse / verhandlungssicher); graphics are not | Note |
| D14 | Task-style bullets | Concrete task bullets (tool + object) pass as a baseline; results are an upgrade, asked for less hard than under `intl` | Note |
| D15 | Cover letter, salary, notice period | Cover letter (Anschreiben) only if the posting asks. Salary expectation (gross per year) and start date or notice period (Kündigungsfrist) go in the cover letter or the online form when the posting asks, not in the CV | Low; Medium if the posting asks and the application has no place for it |
| D16 | Match with references | Titles and dates match the Arbeitszeugnisse (experienced candidates) | Medium |
| D17 | Degree and title | B.Eng., B.Sc., M.Sc., Dipl.-Ing., Dr.-Ing. stated correctly; "Ingenieur" only with an entitling degree | Low |
| D18 | Parse-safe tabular layout | Tab stops rather than Word tables; contact details in the body, not the header | Low |
| D19 | Hobbies | Optional, short, no fault either way. Contested | Note |

**Rebuild for de:** contact details in the body → (optional) Kurzprofil → for students and new graduates Ausbildung first, otherwise Berufserfahrung first → Projekte (students) → Kenntnisse in plain text, grouped → Sprachen with CEFR levels → optional Interessen. MM/YYYY dates everywhere. Students: semester, expected graduation, hours per week and start date in the top third. Leave photo, date of birth and "Ort, Datum, Unterschrift" as the candidate had them, and mention that they are optional.

## intl: US and UK

| ID | Check | Passes when | Severity |
|---|---|---|---|
| I1 | Personal data | No photo, date of birth or age, marital status, gender, children, signature or date line | High |
| I2 | Address and nationality | City and country only. Nationality only as a work-authorization statement. Citizenship or clearance in the header only when the posting requires it | Low |
| I3 | Length | Student or junior over 1 page: Medium ("US norm 1 page; the UK accepts 2"). Over 2 pages below staff or very senior level: High | Medium–High |
| I4 | Profile | UK: a short profile, plus 1–3 key achievements for EE/ME. US: optional for students, recommended for experienced candidates. Never an objective statement | Low |
| I5 | Licences | PE, EIT and CEng shown exactly and only once issued | High if misstated |
| I6 | Clearance | Near the top when the posting requires it; no programme names or classified detail | Medium |
| I7 | File format | A text PDF is fine unless the posting asks for DOCX | Note |
| I8 | Work authorization | When the posting is in another country than the candidate's address, a one-line work-authorization or visa statement (e.g. "Authorized to work in the US" or "Requires H-1B sponsorship"). Work authorization is one of the usual knock-out questions, so a reader who cannot see it may assume the worst | Medium |

**Rebuild for intl:** name and contact line (city, country, email, phone, LinkedIn or GitHub) → optional 2–3 line summary (experienced) → students: Education first; juniors past about 2 years and seniors: Experience first → Projects → Skills in plain text, grouped → Certifications, Languages. "Mon YYYY" dates. Keep to the length matrix.

## Length matrix

| Level | de | intl: US | intl: UK |
|---|---|---|---|
| student | 1–2 pages | 1 page; 2 for MS/PhD | up to 2 A4 pages, shorter for part-time roles |
| junior | usually 1, at most 2 | 1 page | up to 2 A4 pages |
| senior | at most 2, plus an optional one-page Projektliste | cs: 1–2 with page 2 well filled, 2 expected at staff+; ee/me: often 1 until about 10 years | 2 standard; 3 only for very senior roles (contested) |
