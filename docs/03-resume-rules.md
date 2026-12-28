# 03. Resume rules and the resume pass

Default rules. In stage 4, fill in `<data>/RESUME-RULES.md` with the user (copy the template if it is
missing), get their yes and record `rules: confirmed YYYY-MM-DD` in PROGRESS.md. After that the user's
file wins.

## Done when (resume success criteria)

A resume is finished only when ALL of this is true. The builder checks what a script can check, and refuses `--publish` until everything passes:
- [ ] Exactly the agreed page count: one page under 10 years of experience, no blank page.
- [ ] The page is 85 to 96% full of LINES: about 41 to 45 of them, close together. Space between the lines doesn't count. The last of two agreed pages: at least half full ("When there is nothing more" is the one exception).
- [ ] A scope line stands under the employer of the two newest jobs, and the skills have 4 or 5 rows.
- [ ] Every bullet takes one line or two, never three, no last line holds only a word or two (Rule 1), and no banned word (Rule 5).
- [ ] The user confirmed every claim and every number (Rules 0 and 6). Nothing was added to fill the page or a line.
- [ ] You OPENED `preview/page-N.png` and went through the visual checklist.
- [ ] A blind critic put the page next to the closest example, and no gap is left, or the user said that this is everything (step 5), or asked for `--skip-critic` (step 7).
- [ ] The user saw that page and approved it. Only then `--publish`.

## Rule 0. Source of truth

Every claim maps to an entry in PROFILE, STORIES, NUMBERS or SKILLS that the user has confirmed. An old
document, or a note from another AI, is a lead and never a confirmation. No source, no claim.
Unconfirmed is a question, never a silent deletion: never drop a job, a section or a credential that was on their last resume without
asking. AI tools invent certifications, inflate numbers and push "Senior" titles the years don't back. The bar is "true and defensible
in an interview", not an audit. The user is the final fact check. A mistake they catch goes under "Correction history" in RESUME-RULES.md.

## Rule 1. Lines

A bullet takes one line or two. A full line holds about 110 to 120 characters. A page where every bullet is one line that ends at the right edge reads
like a wall, so let the fact decide the length, and never add words to reach the edge. The builder measures the letters and refuses:
- a bullet of three lines or more. Cut or split it.
- a last line with only a word or two, in a bullet, the summary or a scope line. A second line holds three words or more.
- a skills row that doesn't fit on one line.

A short line is fine when it says it all. Three or more bullets under half a line are WEAK: a fact is missing (with what, for whom, how many, since
when, what came of it). Ask for it. The user's own width goes into RESUME-RULES.md as `Line width band (Rule 1): A to B`. A one-line bullet
outside of it is only a LOOK: letters differ in width, and the page decides.

## Rule 2. Structure

- A fixed bullet count per role (`Bullets per role (Rule 2): current N, previous M`), often 7 to 9 and 4 or 5, and 2 for a project.
- One plain line under each employer, before the bullets: how big the place is, their part in it, who they report to.
- Each bullet covers a different lane of the job. No two say the same thing.
- Every bullet makes sense to a stranger: no internal project names, ticket numbers or team jargon.
- Never add or drop a bullet without telling the user.

## Rule 3. Title layers

Application forms and references get the HR-record title. The resume may use a functional title that
describes the same job, never a higher level, and only with the user's OK. LinkedIn is self-described.
Record which title goes where in RESUME-RULES.md.

## Rule 4. Lines that get a call

A reader gives a line one second. A strong one starts with what they did and answers at least three of these: **how many or how big, with
what, for whom, what came of it.**

| Weak | Strong: the same person, after two questions |
|---|---|
| Worked the till (UK) or register (US, Canada) and helped customers | Served about 300 customers a shift on the till and settled refunds and complaints without calling a manager |
| Responsible for deliveries | Drove a van on 60 to 80 drops a day across two counties, with no accident and no late start in four years |
| Cared for residents | Looked after 8 residents with dementia per shift: medicines, meals, washing and a daily call to one family |
| Cleaning and closing | Cleaned a three-floor clinic alone every evening, locked up, set the alarm and ordered supplies on a fixed budget |

The details come from the user, never from you. **People forget what they did, and recognise it when they see it**, so ask with a tick list, in the
first round: about eight things that people in exactly their newest job also do, lettered. Take them from different corners: how many a day, money
and orders, stock, who does what, standing in for somebody, new people, what they changed, complaints, machines and programs, safety, records,
events. "Which of these did you do? Just the letters, and a number or a few words for each." Rough numbers are fine ("about"). A letter they leave out is a no: don't ask again.
Then three letters for the job before: how many a day, whom they trained, what they were trusted with.
A student or a first job: school kitchens, projects, teams, clubs, family and unpaid work instead.

- Their words go on the page, never the words of your list. One bullet for one fact, cause and result together. Two small facts may share one.
- **No padding.** "Alongside leading the team", "on a typical day", "used for the cooking" say nothing. Read each line and ask "so what?".
- No absolutes: never, always, nothing. A count, or leave it out. An exact figure that is only an estimate looks made up: write "about 30%".
  You may calculate from their numbers (52 of 60 is 87%).
- The first line of the newest job is the best match for the jobs they want.
- **The result in bold, in about half of the lines:** `denials fell from **11% to 4%**`. A few words each, so that ten seconds are enough to find them.
- **Summary:** two or three full lines. Who they are, with years and field. The one or two proofs that fit the target best, with the number. Do they want
  something that the jobs below don't show (the city instead of a remote site, another field, days instead of nights)? Then it ends with that.
  Never a wish or a plan ("seeking", "moving into", "ready to"). For a career change the headline names the new field, not a title they never had.
- Current job: present tense for what goes on, past tense for a finished result. Older jobs: past tense. Plain words, no sales talk.
- The user's ear decides. A phrase they call AI-sounding goes, and into VOICE.md.

## Rule 5. One banned list

ONE list in `<data>/VOICE.md`, pasted into every drafting brief, including briefs to another model. Seed:
leveraged, spearheaded, streamlined, seamless, seamlessly, synergy, orchestrated, passionate, dynamic, results-driven,
go-getter, "in order to", "it is worth noting", "responsible for", "helped to", utilized, cutting-edge,
best-in-class, "proven track record", and words that only fill a line: ensuring, successfully, effectively, efficiently, "as needed", "on a daily
basis", "in a timely manner", "a wide range of", "a variety of", fast-paced, high-quality, detail-oriented, hardworking, "team player". No em or en dashes. No semicolons in bullets.
Ask: "Any words that sound wrong where you live or in your industry?" A word the user really uses can be
un-banned under "Allowed" in VOICE.md, so it's never flagged again.

## Rule 6. Locked numbers

Every figure on the page and in a letter has a row in `<data>/NUMBERS.md`: figure, source, status (measured, estimated,
identified). The headline, the summary, the scope lines, the bullets and `--letter` all fail without it, also when a small number is written as a word
("six clinics", "a team of twelve", "a hundred patients"). No row is needed for a year or a date ("from 2017", but not "2017 orders"), a clock time,
a number in a name (Windows 11, Band 5, AS/NZS 3000, 401(k)), a phone number or the job's number (req 4471). Three more, only in these words:
- Experience the job dates show: "7 years in kitchens", "7 years' experience". Not "in 3 months" or "an 18-month backlog": that is a result.
- When and where they can work: "I can start in 2 weeks", "4 weeks' notice", "I live 20 minutes away".
- In a letter, the pay they want ("my expected salary is $60,000") and what the ad says, in a sentence about the employer ("your 18 clinics").

Refused? Confirm it in NUMBERS.md or take it out. The wording keeps the status ("estimated", "identified", never "saved" for identified money).
The Figure column writes the unit (30%, $30, 30 calls): a percentage on the page needs a percentage there, and money needs money.
"Confirmed by user" takes their yes or the date of it. A "no", a "?" or an empty cell is not confirmed.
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
5. Every job: title, employer, city, dates, with ONE date format ("Mar 2023 to Present"). Seasonal work: "May to Sep 2025, May to Sep 2026" or
   "Summers 2025 and 2026".
6. The posting's exact words for skills the user really has ("QuickBooks", not "Quick books"). Never add one they lack.
7. Send the .docx when a form takes either, unless the posting asks for PDF. Both must be real text.
8. One page under about 10 years of experience. Two at most after that.
9. After an upload, read the autofilled fields and fix what the parser got wrong (docs/07).

`tools/build_resume.py` takes care of 1 to 5, and checks 7 and 8.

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

Start with one resume. Add a variant only for a clearly different lane. The user wants to keep their own hand-made Word file? Give them the
new lines to paste, and check the page with `tools/check_render.ps1` or `.sh`.

## The resume pass

1. **Facts.** ONE message before you draft: the titles, dates, degrees (finished?), certificates and numbers of the old resume as a numbered list for
   a yes, and the tick list of Rule 4. No old resume? Only the tick list. A draft from an old resume alone is always weak.
2. **Draft once**, all sections, against Rules 0 to 7: `<data>/resume/resume.md`, in the format of the ONE example that is closest
   (`examples/benchmarks/README.md`). It is also the bar: take its habits, never its facts or sentences. Read your draft as the user would say it: if
   it sounds like an AI resume, rewrite it.
3. **Build:** `<python> tools/build_resume.py <data>/resume/resume.md`. It puts the result in `draft/`, runs the
   QUALITY GATE and renders the page images. The live resume stays as it was. **Loop until nothing FAILs.** "Page fill" under 85% (under 50% on a second page)
   means that facts are missing, not words: look for confirmed ones in PROFILE, STORIES and SKILLS, ask the user, build again. WEAK is a line a recruiter stumbles over. LOOK lines are for you to judge. Paper is US Letter unless RESUME-RULES.md says `Paper: A4`.
4. **Look at it.** Open every `preview/page-N.png` (Claude Code: read the PNG file. Codex: view the image. Antigravity: `read_file`) and go through the visual
   checklist below. Fix and rebuild until every item passes. A script can't see a page.
5. **Compare it with the example, blind:** `<python> tools/compare.py --with <first-job, hands-on, office or new-field>`. It covers the names and
   contact lines and prints a brief for ONE fresh critic that has not seen this conversation: a new session (Claude Code: `claude -p` in an empty folder,
   or a new chat. Codex: a new session. Antigravity: `invoke_subagent`), on the strongest model you can use at high effort, never a fast or mini one.
   The critic scores both pages without knowing whose they are. Employers, schools and towns can still be read on the pictures. Without the two
   picture add-ons it compares the words, with names, employers, schools and towns taken out (one that is only mentioned in passing can stay).
   A helper started from this chat may get the user's messages along, so the critic's last line has to read `Nothing gave it away`. It knew these
   pages or people, or something told it who made one? Its scores don't count: start another. Give its first and last line back:
   `<python> tools/compare.py --scores "<first line> <last line>"`. A gap is a score under 3, a 3 where the example has 4 or more, or three points or more
   behind in all (4 4 4 4 against 5 5 5 5). The look needs one point more, because the builder takes care of it. Behind on craft, order or look: that is
   your own work, the user hears nothing about it. Behind on facts: the critic's questions go to the user, word for word. Rewrite, build, compare
   again. It is about how well the page tells what this person did, not how much that is, so a first job can hold up next to a long career. Only the
   user can end it with a gap left. A user who wants a second opinion can give the two covered pictures and the brief to another AI chat. A free one is fine.
6. **Show the user** the page image. Apply their corrections without re-arguing, then build again (the gate
   reruns).
7. **Publish** what the user approved, with the same options as the last build: `<python> tools/build_resume.py <data>/resume/resume.md --publish`. The version before goes to `history/`.
   The user has seen the page and wants it live without the comparison of step 5, or with its gaps? Add `--skip-critic` (also spelled `--user-approved`): it
   warns and publishes. Only when they ask for that. Checks that FAIL still have to be fixed.
8. **Record** in PROGRESS.md: `resume: approved YYYY-MM-DD (gate: automatic PASS, visual PASS, user approved): <paths>`. After `--allow-short`:
   `(gate: short page agreed, visual PASS, user approved)`. After `--skip-critic`, when it warned: `(gate: automatic PASS, comparison skipped on the user's wish, visual PASS, user approved)`.

No Word and no LibreOffice? The Word file is in `draft/`. The user opens it in Word, Google Docs or Pages and saves it as a PDF with the same name next to
it. Do steps 4 and 5 on that, and when the user approves: `<python> tools/build_resume.py <data>/resume/resume.md --publish`.

### Visual checklist (step 4)

1. The page is full of text: no empty block at the bottom, no air between the lines. Put it next to the example's picture: does it look as
   full? If not, facts are missing. No stray blank page.
2. The top third says who they are and what they do, at a glance.
3. No bullet over two lines, each skills row on one. No last line with only a word or two, no heading alone at the bottom.
4. Name, headline and contact line on the left. Dates in one straight right-hand column.
5. Every item of a kind looks the same. Nothing cut off, overlapping, or shown as boxes or odd characters.

### When there is nothing more

After the tick list, ask "Is that everything, or is there more?" They say that was all, or want to stop? That ends the questions, at once. Write their
words into `<data>/DECISIONS.md`:
`YYYY-MM-DD | finished as it is, nothing more to add after the tick list: "<what they said>" | revisit when: a new job, course or project`
(or `finished as it is, the user wants to stop: "..."`). Page under 85%? Build with `--allow-short`: it takes a roomier layout, so
that a short page looks finished too. An answer to one narrow question ("no awards") is not that line. The critic still sees the page: that costs
the user nothing. The line has no end date, so `--allow-short` keeps working with it. When a new job, course or project comes, ask again and take the old line out.

## In a chat, without files

For a user in a normal chat, often on a phone: do what the text block in [`prompts/1-resume.md`](../prompts/1-resume.md) says, as if they had pasted it. A first version stands there after three answers.
Everything above about truth and wording holds. The builder, the line widths, the page images and the critic don't apply there.

## Using an existing resume (quick start)

For a user on the quick start (AGENTS.md) who applies with the resume they uploaded. Rule 0 still holds: the file shows
where a claim came from, not that it is true.

1. **List** every fact a reader could check: each employer, title and dates, each degree and certification
   with its status, and every number. For EVERY job, also ask: "What is your title in HR's records, the one
   a reference check would confirm?" Ask even when the resume's title looks official: the resume may show a
   functional title (Rule 3). Save that answer as the HR-record title. Forms use it.
2. **Confirm** them in ONE numbered message. The user answers "right", "wrong" or "change to ...".
3. **Save** each confirmed fact in PROFILE.md (history, education, certifications) or NUMBERS.md (the date
   in "Confirmed by user"). Forms are filled from these files, never from the resume's wording.
4. **All of it right and up to date?** A Word file first gets `<python> tools/build_resume.py --check-docx <file>`: comments, tracked
   changes and hidden text go to the employer with it. Then copy the file unchanged to `<data>/resume/live/`. **Anything wrong, missing, out
   of date or found by that check?** Don't patch the old file. Write the confirmed facts into `<data>/resume/resume.md` and build it (the resume
   pass, steps 3 to 8). That is one command, and it looks better than the old one. A version with a wrong or unconfirmed claim is never uploaded.
5. **Record** an unchanged file as `resume: existing, claims confirmed YYYY-MM-DD: <path> sha256 <first 12 characters>` in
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
