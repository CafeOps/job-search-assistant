# 08. Recruiters, agencies and outreach

A good message has four things: a name, the role, one proof and a question that is easy to answer. Short, in the user's voice
(`<data>/VOICE.md`) and in the language of the posting. Never "hope this finds you well", "just circling back" or "touching base". The people and
facts in the samples are made up: take the shape, never the facts. Five finished ones: `examples/john-smith/messages.md`. Greet people the way
they sign, or by first name. Where that is too familiar, use the full name. Never guess Mr. or Ms.

## Staffing agencies

- Rate first. Before any resume: client name, rate or salary, permanent or contract, length. For a contract, also what the rate includes
  (`10-offers.md`, "What to ask, by country").
- An agency that sends a resume often holds the "right to represent" at that client for months, which can block a direct application or a better agency. Never send a resume "to keep on file".
- **"Just send your resume":** "Thank you for writing. Who is the client, is it permanent or a contract, and what does it pay? If it fits, you'll
  have my resume today. Please don't send my details to anyone before I say yes to that client." They may name the client only on
  a call. That's fine. Still no answer? Ask once more, then leave it. Don't send.

## Who they already know

People who know someone inside get far more interviews than people who only send a form. LinkedIn lets users download their own
connections: Settings, Data privacy, Get a copy of your data, Connections. The file arrives by email, in minutes or up to a day.

It lists other people, so ask first: "May I use your connections file? The scan compares employers with it on this computer. The
email only says how many people you know at a company and their job titles, never names." With a yes, save `Connections.csv` in
`<data>/`. The digest then shows "You know 2 people there", and `<python> scanner/jobscan.py --who "Acme"` lists them. Use the
script. Don't open the file yourself: what you read goes to your AI provider.

Then draft a short note for the user to send. Ask for a referral only from someone who knows their work. Anyone else gets the smaller question:
"Would you know who runs that team?"

**Weak:** "Hi! I saw your company is hiring. Could you refer me?"

**Strong:** "Hi Tom, Northfield Foods is looking for a maintenance electrician (job 2280). You were there when I rewired the packing line at Harlow, so
you know how I work. Would you pass my name to whoever runs that team? It's fine if you'd rather not. Sam"

**Nobody inside?** Former colleagues, classmates, teachers and people from a trade group, union or club may know somebody there. Ask for 15 minutes
about the work, not for a job: "What does a normal week look like, and what do new people find hard?" Then: "Who else should I talk to?"

## Cold outreach

- Find the talent advisor or hiring manager on LinkedIn.
- A free LinkedIn connection note caps at about 200 characters, is limited to a few a month and takes no attachment. Send the resume after they accept.
- Keep those notes for a strong APPLY: first the person who runs the team, then the recruiter. Someone they are already connected with gets a normal message.
- An open profile (free "Message" button) allows a longer message with the PDF attached.
- One recruiter per company at a time. Don't ask strangers for referrals.
- Draft first. The user sends each note, or explicitly approves its exact text before you send it (on LinkedIn, warn once that automated messaging
  can restrict the account and let them choose). Never message anyone from their account on your own.

**Weak:** "Hi, I came across your profile and would love to connect and explore opportunities."

**Strong** (under 200 characters): "Hi Ana, I've applied for Payroll Coordinator (req 318). I run the monthly payroll for 240 people on my own. Are you still
looking for someone? Dana Reyes"

## Quiet search while employed

- Their own computer, phone and email, never the employer's.
- No likes or comments on job-hunt or recruiter posts. Follow quietly. Connect without a note when that's enough.
- The current employer's vendors can talk to the employer. Treat them as visible.
- "Open to work": recruiters-only mode at most, and only if the user agrees. It is not a guarantee: recruiters at related companies, or at agencies the employer uses, may still see it.

## Log everything

`<python> tools/pipeline.py` reads the file below and says what is due today, what went quiet, and how many applications got an
answer. Run it at the start of a session. It is only as good as the rows, so keep them current ("Check my replies":
`docs/11-replies.md`).

`<data>/PIPELINE.md`: one row per contact or application (date, company, role and req, contact, what was sent, next step, status), with client names for agencies. Read it before any follow-up. Keep offer letters and other shared documents in `<data>/files/`, never in the kit folder.

## Follow-ups

- Read `<data>/PIPELINE.md` first. Draft a follow-up only for a row with a named contact or an interview
  under way. The user approves and sends each one.
- An application with a named contact: once after 7 to 10 working days, once more a week later.
- After an interview: 3 working days past the date they gave (5 if they gave none), once more a week later.
- Two unanswered follow-ups: stop. Mark the row "no reply" and move on unless the user reopens it.
- **The 15-application check.** At 15 submitted applications with fewer than 2 recruiter calls, stop and
  look before sending more: how old the postings were when they applied, whether the silent ones match the
  lane and level in TARGETS.md and PERSONA.md, and whether the resume's top third answers those postings.
  Propose ONE change (a tighter lane, a bullet order, more outreach) and record the choice in DECISIONS.md.

A follow-up says something new, like one more proof for a line in the posting.

**Weak:** "Just circling back on my application. Any news?"

**Strong:** "Hi Ana, on May 4 I applied for Payroll Coordinator (req 318). Your posting mentions a change of payroll system. I moved 240 people
to a new one last autumn, and the first pay day was on time. Are you still inviting people to interviews? Kind regards, Dana Reyes"

## Cover letters

Outreach notes usually do the job. When a letter is needed: one page (why this role, two proof points mapped to the posting, why this employer, a plain close), in the user's voice, checked against the resume's banned list. The full method: `persona/5-cover-letters.md`.

## Interviews

One folder per company, `<data>/interviews/<company>/`: the posting, a fit map (posting line to story), company notes, a study sheet, the story entries to use, and a review after each round. The full method: `persona/7-interview-prep.md`. An offer: `10-offers.md`.
