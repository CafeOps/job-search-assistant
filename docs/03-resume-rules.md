# 03. Resume rules and the resume pass

Default rules. In stage 4, fill in `<data>/RESUME-RULES.md` with the user (copy the template if it is
missing), get their yes and record `rules: confirmed YYYY-MM-DD` in PROGRESS.md. After that the user's
file wins.

## How rules are made

Rules come from mistakes. When the user catches one (a chopped line, an extra bullet, an invented cert, a
word that sounds fake), add a dated line under "Correction history" in RESUME-RULES.md: what went wrong and
why. A rule with its reason survives. A bare rule gets argued away.

Flag a concern once. If the user keeps the thing, log it in `<data>/DECISIONS.md` and never raise it again.

## Rule 0. Source of truth

Every claim maps to an entry in PROFILE, STORIES, NUMBERS or SKILLS that the user has confirmed. An old
document, or a note from another AI, is a lead and never a confirmation. No source, no claim.
Unconfirmed is a question, never a silent deletion. Put every unconfirmed claim from their own documents
(a job, a title, a degree, a certificate, a skill, a number) in ONE numbered list for a yes or no. Never
drop a job, a section or a credential that was on their last resume without saying so and asking. AI
tools invent certifications, inflate numbers and push "Senior" titles the years don't back.
The bar is "true and defensible in an interview", not an audit. The user is the final fact check.

## Rule 1. Line width

Each bullet fills one line. Find the user's band on the built page: the longest bullet that still fits on
one line sets the top, about 15 characters less is the bottom. Record it in RESUME-RULES.md as
`Line width band (Rule 1): A to B`. Character count is a proxy. The page image is the proof.

## Rule 2. Structure

- A fixed bullet count per role (`Bullets per role (Rule 2): current N, previous M`), often 5 or 6 and 3 or 4.
- Each bullet covers a different lane of the job. No two say the same thing.
- Every bullet makes sense to a stranger: no internal project names, ticket numbers or team jargon.
- Never add or drop a bullet without telling the user.

## Rule 3. Title layers

Application forms and references get the HR-record title. The resume may use a functional title that
describes the same job, never a higher level, and only with the user's OK. LinkedIn is self-described.
Record which title goes where in RESUME-RULES.md.

## Rule 4. Voice

- Plain and factual: a capable person describing their own job, not a sales page.
- Capability, not an event log: what they do, with at most one proof point.
- Metric bullets: result, number, how. Scope bullets stay scope-led. Never invent a metric to fill the shape.
- Current role: present tense for ongoing work, past tense for a finished result. Older roles: past tense.
- The user's ear decides. A phrase they call AI-sounding goes, and into VOICE.md.

## Rule 5. One banned list

ONE list in `<data>/VOICE.md`, pasted into every drafting brief, including briefs to another model. Seed:
leveraged, spearheaded, streamlined, seamless, seamlessly, synergy, orchestrated, passionate, dynamic, results-driven,
go-getter, "in order to", "it is worth noting", "responsible for", "helped to", utilized, cutting-edge,
best-in-class, "proven track record". No em or en dashes. No semicolons in bullets.
Ask: "Any words that sound wrong where you live or in your industry?" A word the user really uses can be
un-banned under "Allowed" in VOICE.md, so it's never flagged again.

## Rule 6. Locked numbers

Every figure on the page has a row in `<data>/NUMBERS.md`: figure, source, status (measured, estimated,
identified). The wording keeps the status ("estimated", "identified", never "saved" for identified money).
Never add separate figures into one total. A figure the user picked is locked. Repeating an unconfirmed
claim in a new draft doesn't confirm it.

## Rule 7. Certifications

Held certifications only, exact names. A similar name can be a different certificate. In-progress ones stay off
unless the user asks for an "in progress" line.

## Rule 8. Other AI models

Another model may critique or reword. It never supplies a fact. Check what it returns against Rules 0 and 5.

## ATS readability

Most applications are read by software first (Workday, Greenhouse, Lever, iCIMS, Taleo, SuccessFactors).
If it can't read the file, no person sees it.

1. One column. No tables, text boxes, sidebars, graphics, icons, photos, skill bars or charts.
2. Contact details in the page body, line 2. Parsers often skip headers and footers.
3. Standard section names: Summary, Skills, Experience, Projects, Education, Certifications.
4. A plain font (Calibri, Arial, Cambria, Georgia) at 10 to 12 pt. Real bullets.
5. Every job: title, employer, city, dates, with ONE date format ("Mar 2023 to Present").
6. The posting's exact words for skills the user really has ("QuickBooks", not "Quick books"). Never add one they lack.
7. Send the .docx when a form takes either, unless the posting asks for PDF. Both must be real text.
8. One page under about 10 years of experience. Two at most after that.
9. After an upload, read the autofilled fields and fix what the parser got wrong (docs/07).

`tools/build_resume.py` builds to rules 1 to 5 and checks 7 and 8 itself.

## Files and names

Files are `First_Last_Resume.docx` and `.pdf`. A variant adds one word: `First_Last_Resume_Healthcare`.
Recruiters see the file name, so never "resume_final_v3".

```
<data>/resume/resume.md                source text (the AI edits this, then builds)
<data>/resume/live/                    ONLY the current .docx and .pdf. Never upload from anywhere else
<data>/resume/draft/                   the last build. It becomes live when the user approves it
<data>/resume/history/NN_YYYY-MM-DD/   every replaced version, with a line in history/README.md
<data>/resume/preview/page-N.png       the page images from the last build
<data>/source/harvest/                 old resumes found on the computer (docs/02)
```

The builder keeps this layout and never deletes. Start with one resume. Add a variant only for a clearly
different lane, and note which rules bind it. If the user keeps a hand-made Word file as the master, edit a
copy of it with python-docx (swap the first run's text, blank the rest, clone a middle bullet) and run
`tools/check_render.ps1` or `tools/check_render.sh` for the page check.

## The resume pass

Write `<data>/resume/resume.md` in the format of `examples/john-smith/resume.md`, then:

1. **Facts.** List every claim the version needs. Confirm them with the user in ONE numbered message.
2. **Draft once**, all sections, against Rules 0 to 7. Cut any line you yourself think is risky. Read it as
   the user would say it: if it sounds like an AI resume, rewrite it.
3. **Build:** `<python> tools/build_resume.py <data>/resume/resume.md`. It tries five layouts, keeps the fullest one that fits the page
   limit, puts the result in `draft/`, runs the QUALITY GATE and renders the page images. The live resume stays as it was. Fix every FAIL in
   resume.md and build again. LOOK lines are for you to judge. A page that isn't full asks for more true content from STORIES. If there is none, a
   short honest page is fine: never pad it. Paper is US Letter unless RESUME-RULES.md says `Paper: A4`.
4. **Look at it.** Open every `preview/page-N.png` with your image viewer (Claude Code: read the PNG file.
   Codex: view the image). Go through the visual checklist below. Fix and rebuild until every item passes.
   Never skip this step. A script can't see a page.
5. **One critic.** A reviewer with a fresh context (Claude Code: a new subagent. Codex: a new session)
   gets the PDF, the page image and, for a targeted version, the job posting. It returns findings only,
   without knowing who wrote it. One critic per version, never a panel. Its verdict never overrides the user.
   If your tool can't start a fresh reviewer, skip this step and say so.
6. **Show the user** the page image. Apply their corrections without re-arguing, then build again (the gate
   reruns).
7. **Publish** what the user approved: `<python> tools/build_resume.py <data>/resume/resume.md --publish`. The version before goes to `history/`.
8. **Record** in PROGRESS.md: `resume: approved YYYY-MM-DD (gate: automatic PASS, visual PASS, user approved): <paths>`.

No Word and no LibreOffice? The Word file is in `draft/`. The user opens it in Word, Google Docs or Pages and saves it as a PDF with the same name next to
it. Render or screenshot that, do step 4 on it, and when the user approves: `<python> tools/build_resume.py <data>/resume/resume.md --publish`.

### Visual checklist (step 4)

1. Page count as agreed. No stray blank page.
2. The page looks full and balanced: content reaches the bottom fifth, no large empty block.
3. Every bullet on one line. No orphan word on a line of its own.
4. Name, contact line and headline centered. Dates and locations in one straight right-hand column.
5. Every item of a kind looks the same: same font, size, weight, spacing and indent.
6. Nothing cut off, overlapping, or shown as boxes or odd characters.
7. No heading stranded at the bottom of a page.
8. The top third says who they are and what they do, at a glance.

## Using an existing resume (quick start)

For a user on the quick start (AGENTS.md) who applies with the resume they uploaded. No rebuild, no style
rules and no quality gate. Rule 0 still holds: the file shows where a claim came from, not that it is true.

1. **List** every fact a reader could check: each employer, title and dates, each degree and certification
   with its status, and every number. For EVERY job, also ask: "What is your title in HR's records, the one
   a reference check would confirm?" Ask even when the resume's title looks official: the resume may show a
   functional title (Rule 3). Save that answer as the HR-record title. Forms use it.
2. **Confirm** them in ONE numbered message. The user answers "right", "wrong" or "change to ...".
3. **Save** each confirmed fact in PROFILE.md (history, education, certifications) or NUMBERS.md (the date
   in "Confirmed by user"). Forms are filled from these files, never from the resume's wording.
4. **Fix** anything wrong in a copy (the python-docx method in "Files and names"), keep the original in
   `<data>/source/`, and put the fixed copy in `<data>/resume/live/`. A version with a wrong or unconfirmed
   claim is never uploaded. If the user won't change it, offer the full resume pass instead.
5. **Record** `resume: existing, claims confirmed YYYY-MM-DD: <path> sha256 <first 12 characters>` in
   PROGRESS.md. Get the hash with
   `<python> -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" <file>`.
   A file whose hash no longer matches needs a new check. Never write the `approved (gate: ...)` line for a
   resume that didn't go through the gate.

The full resume pass stays available at any time.

## Quick update (a new cert, title or win)

For a user with an approved resume and one new confirmed fact. No intake and no persona build.
1. Confirm the details (the cert's exact name, code and date. The HR title and month. The story's part,
   result and number) and add them to PROFILE, STORIES, NUMBERS and SKILLS.
2. Edit `<data>/resume/resume.md`. If the bullet count is fixed (Rule 2), the new bullet replaces the
   weakest one, and you tell the user which.
3. Build, look at the page and get their approval, as in the resume pass.
4. Update "Last resume update" in RESUME-RULES.md and the `resume: approved ...` line in PROGRESS.md.
   Remind them once to rerun the consistency check in `persona/6-public-profile.md`.

## Staleness check

At the start of a resume session, read the "Last resume update" date in RESUME-RULES.md. If a new cert,
title or finished result with a number landed since, or 8 weeks passed, mention it once. If declined, drop it.
