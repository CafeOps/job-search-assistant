# Persona 6. LinkedIn and the public profile

Goal: LinkedIn and every other public page say the same thing as the resume, and a stranger sees in ten seconds what this person
does. Recruiters and background checks compare them. LinkedIn often moves its buttons and limits: trust the screen over this guide.

**LinkedIn only, or no persona build?** Copy `PERSONA.md` and `SKILLS.md` from `templates/persona/` into `<data>/`, unless they are there.
Take the facts from the approved resume, or from the claim check of the one they have (`../03-resume-rules.md`). A wrong fact in it: save
the right one, and leave the `resume:` line at `imported, claims unconfirmed`. No resume: ask for each job's employer, title and months
(PROFILE.md). Always ask what they do day to day, how much of it (how many, how often, with whom) and with what, which jobs the page should speak to (TARGETS.md),
which title LinkedIn should show (Rule 3), and whether the search is quiet.

## What counts most

The newest job, the headline, the first sentence of About and the top two skills, in that order. Not the banner.

**Remove before you add.** Beginner badges, practice projects, old posts and basic skills lower the level a reader guesses. For a
newcomer, or someone changing fields, the ones that fit the new job are the proof, so those stay. Always leave something a stranger
can check: a licence, a link, a finished project, a recommendation.

## Before the first edit

- **Save the old version.** Have them open every "show all" and save or paste the page and the posts into a dated file in
  `<data>/source/linkedin/`. LinkedIn keeps no old versions.
- **Two switches tell the network:** "Share profile updates" (Settings, Visibility) for the account, and "Notify network" on the form
  for a job. Check that one before every save. Even with both off, whoever opens the profile sees an edit at once.
- **Quiet search?** Both switches off, and follow `../08-outreach.md`, "Quiet search while employed": no public "Open to work" banner, and
  nobody at the current employer is asked for a recommendation. A full rewrite in one evening gets noticed, so spread it over a week or
  two. A fact that stands in two places still changes in both on the same day.

## Who edits

You draft every field under "Profile text" in `<data>/PERSONA.md`, note it in PROGRESS.md, and put the full text in the chat too. The user approves each one and, by default, pastes it in.
If they explicitly ask you to type or click on LinkedIn, warn once, in one line, that it can restrict accounts that an AI agent works in.
Then follow their call. They still approve each field and each save.

## Field by field

- **Headline** (about 220 characters): the LinkedIn title layer, plus two or three true strengths in the words of the jobs they want.
  No job yet: the degree or the trade. Never "seeking opportunities", and never a title that needs a licence they don't hold.
- **About** (about 2,600 characters): first person, in their voice. It opens with the one-liner, job title first: visitors who aren't
  signed in may see only about 85 characters. Then the daily work and its scale, two or three proof points, a tools line. What they
  want next, here or in the headline, only if the search is public.
- **Experience.** Title per the title layer. Employer and months exactly as PROFILE.md. Pick the employer by its full name: the list
  has near-twins with the same logo. One line on what they look after and for whom, then a few bullets: what they did, and
  what changed. The how is for the interview. The newest job gets the most space.
- **Skills.** Confirmed rows in SKILLS.md: "daily at work" and "project at work". "Study or lab" only for a newcomer whose project,
  placement, coursework or certificate shows it. LinkedIn shows two until somebody clicks: put the two they most want to be asked
  about on top (Reorder, in the menu of the full list. It saves by itself). Cut basics, duplicates, tools unused for three years, and
  anything they couldn't answer a question on, but ask about each one. Skills are also tags on the forms for jobs, schools and
  certificates: remove them there first.
- **Education and certificates.** Exact names, and the issuer's public link: one copied from their own account can lead strangers to a
  sign-in page. A licence number only if they want it public. An unfinished degree gets an end year only if the date is firm: once
  that year has passed, it reads as finished.
- **Photo:** a recent one, crop and light only. Show it to someone who knows their face. **Banner, custom URL:** their choice.
- **Featured, projects, publications:** nothing that belongs to an employer or a client. **Recommendations:** the user asks, you draft
  the request. None are ever written for someone to sign.

## Public, or only for the interview

Their manager, customers and competitors read this page too.

- Every "fixed X" tells strangers that X was broken there. The skill is fine ("finds and repairs faults"). An employer's or customer's
  fault, or a safety or security gap, isn't.
- No names of patients, clients or colleagues, and no details that point to one of them. For each figure ask: "OK to publish this?" The
  default is scope without the figure.
- Say what a percentage is a percentage of. A number that anyone can look up has to match the public one (for an older
  job: of that year).
- No "best", "first" or "zero" that they can't prove. It starts arguments.
- Say when something was coursework, a placement, volunteering or their own project. Written like paid work, it makes people doubt the
  rest.

A strong story that can't be public is marked "interview only" in STORIES.md.

## In their own words

Before you draft, ask: "How would you tell a friend what you do?" Start from that sentence. VOICE.md applies, and only the user adds to
its list. What sounds like AI is a sentence that fits anyone's page, bullets of one shape, or a lesson at the end. Use the plain words
of the trade, the thing and its size, and one line only this person would write.

## Going live

1. The order: skill tags on the forms, the skills list, headline, About, older jobs, the newest job last.
2. The form for a new job asks about the headline once title and employer are in, with LinkedIn's short version already chosen. Pick the
   current headline.
3. LinkedIn may offer a ready-made post. Nothing goes out until the user presses the button. On a quiet search, close it.
4. Compare the live page with the approved text, line by line. Not all in one day? Keep what is left to paste under "Open questions" in
   PROGRESS.md.
5. **Look as a stranger:** signed out, in a private window, open the profile, every certificate link, and old sites and posts. The jobs
   may be blurred while an old post is open to everyone. The user sets what visitors see ("Public profile & URL"). Then search their name as
   a recruiter would: old resumes on job boards, old profiles. They decide what to clean up. Search engines can show an old version for
   weeks or months.

## A blind read, for a full rewrite

With the user's OK, give the old and the new text, without a name or a backstory, to two or three readers (people or AIs) who don't know
them. Some get the new one first. Ask what this person does, at what level, and which line they doubt. When two stumble over the same
line, fix it. They can't know what is true or how the user talks: take the problem from them, never the sentence. And don't chase a score.

## Other pages

- Code hosting, for those who have it: the one-liner, and a few projects that say what they are and how to run them. Check for passwords
  and keys first. An employer's code is never public.
- A portfolio site, an email signature, speaker or author bios (PERSONA.md), the links in the resume's contact line.
- Job-board profiles: the same facts. On a quiet search, set the resume there to private.

## The consistency check

One table in PERSONA.md: each fact (job titles, employers, start and end months, degree status, certificates, numbers) against the resume,
LinkedIn, the application forms and any other page. A mismatch that isn't a recorded title layer is fixed, or decided in
`<data>/DECISIONS.md`. Run it after every change to the resume or the profile.

## Posts

Draft on request only. Nothing is posted without the user approving the exact text. On a quiet search, no job-hunt signals. Before a
post about the employer, ask whether they have rules for that.

## Done when

PERSONA.md "Profile text" holds every field, the user approved each, the live page matches, the consistency check is clean, and
PROGRESS.md says `persona: profile text approved YYYY-MM-DD`. Note in DECISIONS.md what would reopen it, like a new job or licence. Polishing past this
point costs more than it gives.
