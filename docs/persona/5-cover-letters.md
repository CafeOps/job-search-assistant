# Persona 5. Cover letters and short answers

**Only a letter wanted?** One message with four questions at most, then write. Show the resume facts that the letter will use in one line to
confirm, not one question each. Then ask for one moment at work that shows what the ad asks for most, why this job, and what should stay out.
Something the letter doesn't use needs no question. "Just the letter, please" is their word that this is all for the letter, not for the resume: ask nothing more, and the
critic's questions stay with you. This replaces PERSONA.md and the stories below.

## When to write one

Only when the posting asks for a letter, the form has a required letter box, the letter goes to a named
person, or the application needs explaining (a stretch, a career change, a gap, a move). Otherwise skip it.
An outreach note usually does more (`../08-outreach.md`).

## Before writing

- The posting, and a fit map: its top needs, each with the story that answers it.
- PERSONA.md and VOICE.md.
- One true reason for this employer. ASK: "Why this company, in your own words?" If the honest answer is
  "the job fits and the pay is right", the letter says why the job fits and skips the praise. If they draw
  a blank, pick one concrete thing from the posting (the problem the team has, who it serves, a rule it must
  meet) and ask whether that problem interests them. The best letters name the posting's problem and show
  how the user has already solved one like it.

## The shape

250 to 350 words, one page. Before you write, open the closest of the two letters in `../../examples/benchmarks/README.md`: that is the bar.
A letter is one case with one or two deep proofs, each tied to this employer. It is not a list of small stories.

1. **Opening**, two or three sentences: the job (title and req number), who they are (the one-liner), the
   one reason they fit. Never "I am writing to apply" or "I was excited to see".
2. **Proof.** The posting's top need, and the story that answers it: what they did, how big, what changed.
3. **Second proof**, or the explanation the application needs, in two plain sentences.
4. **Why here**, one or two sentences: the user's own reason. Never praise copied from the company's site.
5. **Close.** A practical detail that matters (location, start, work authorization), a plain thank-you, the
   name.

## Rules

- Every sentence traces to STORIES, NUMBERS or PROFILE (AGENTS.md rule 1). Numbers keep their status word.
- Every number about the user has a confirmed row in `<data>/NUMBERS.md`, also one written as a word ("six clinics"). `--letter` refuses the letter
  otherwise. Only a letter wanted? Write the numbers they confirm there first. Fine without a row: dates, "7 years' experience" when the resume's
  dates show at least that (not "in 3 months": that is a result), the req number, the pay they ask for ("my expected salary is ..."), when they can
  start ("I can start in 2 weeks"), and what the ad says, worded as theirs ("your 18 clinics", "you ask for 3 years"). Save the ad as
  `<data>/applications/<company>-<req>-posting.md`, and the letter may name its numbers, with the same word after them ("18 clinics"), in a sentence
  that doesn't say I, my or we. The `<company>` of the file's name is the employer, written out: `care-uk-4471.md` is Care UK.
- Don't repeat resume bullets word for word. Add the how and why the bullet had no room for.
- The same title layer and contact line as the resume.
- Address a named person only if the posting names one. Otherwise "Dear Hiring Manager".
- No salary, unless the posting requires it. Then use the answers in SCREEN.md.
- Check the company name, job title and req number last. A letter with the previous company's name ends the
  application.

## The paragraph bank

`<data>/cover-letters/BANK.md`: one approved paragraph per theme in PERSONA.md, with its stories. A letter
is then an opening, two bank paragraphs picked for the posting, a fresh "why here" and a close. Read the
whole letter against the posting each time anyway.

## Files

- Text: `<data>/cover-letters/<company>-<req>.md`.
- A form's text box: plain text, no formatting. Check the character limit, paste, then re-read the breaks.
- An upload: `<python> tools/build_resume.py --letter <data>/cover-letters/<company>-<req>.md` makes the Word file and the PDF in
  the look of the resume, checks length, numbers and banned words, and renders the page. Look at it. No Python packages? Give the user the text
  to paste into their word processor.
- **Compare it before the user sees it as finished:** `<python> tools/compare.py --with office --letter <the same file>` (`new-field` when the letter
  explains a change). A blind critic scores it next to a proven letter, as for the resume (`../03-resume-rules.md`, step 5), until it holds up or the
  user says it is good. Never copy a sentence or a fact from the example.
- The user approves the exact text. Record the letter in the application's handoff and in PIPELINE.md.

## Short answers on forms

- "Why do you want to work here?": three to five sentences, same rules as the letter.
- "Tell us about a time you...": one story from STORIES.md in four sentences: the problem, their part, the
  result, what they'd do the same or differently.
- A thank-you after an interview: three sentences about the conversation, to the interviewers only. The
  user sends it.
