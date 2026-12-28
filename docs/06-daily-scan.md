# 06. Daily job scan

`scanner/jobscan.py` finds new postings, filters them by the user's settings and writes a plain-text digest. The run
script emails it, then marks those jobs sent. A failed email keeps them queued, and the next digest says it failed.

It works for any trade. A person without an AI uses `scanner/start.py`, which asks a few questions and writes the same settings.

## Where the jobs come from

Use as many as fit. More sources means fewer empty days.

| Source | Good for | Setting |
|---|---|---|
| LinkedIn search | finding jobs by words | `keywords` and `linkedin.searches` |
| LinkedIn, by employer | "any school board", "these 12 hospitals" | `linkedin.employers` |
| Employers' own job sites | the most reliable, straight from the employer | `watchlist` |
| Official job services | every trade, no login | `job_banks`: `canada-job-bank`, `nhs-jobs`, `teaching-vacancies` (England) |
| LinkedIn job alert emails | jobs LinkedIn picks for the user, with no searching at all | `job_alerts` |

LinkedIn is read the way anyone sees it while signed out: no login, no account. It turns some requests away, so the scan reads one page every 5
seconds, waits when it is refused, and stops when LinkedIn keeps saying no. It runs on the user's computer, because job sites block most cloud servers.

## 1. Build the settings

Start from the closest file in `examples/searches/` (fourteen kinds of work, each a complete working file) and copy it to `<data>/scanner-config.json`,
never over one the intake already started. Then make it theirs. `scanner/config.example.json` shows every setting there is.

**Which jobs to look for**
- `keywords`: 3 to 10 job titles, the way employers write them. LinkedIn matches words loosely, so a long phrase finds more noise, not less.
- `linkedin.searches`: places. `{"location": "Leeds, England, United Kingdom", "distance": 15}` (miles), or `{"location": "Canada", "remote": true}`.
  One search reads the first 60 jobs. LinkedIn's public search can't filter on remote work, so the scan believes the posting: a job that never says it is
  remote is left out.
- `linkedin.employers`: employer names as LinkedIn writes them, ten per search. Best choice when the user wants a kind of employer.

**Which jobs to keep**
- `wanted_titles`: words a good title has. Add the other names of the job (nurse, RN, practitioner). A posting whose text says "we are looking for a
  nurse" counts too.
- `skills`: optional. The user's skills, tools, licences. They decide the order. `min_skills`: how many a posting must name, 0 for "none needed".
  `min_skills_other_titles`: how many when the title is not on the list. A list inside the list is one skill with several names: `["registered nurse",
  "rgn"]`. Leave out words that every posting has, like "communication". `must_mention`: at least one of these has to be there. Use it for a licence, or not
  at all.
- `title_exclude_words`, `title_exclude_seniority`: titles to skip. A word inside one of their own titles is never held against it ("staff" in "staff
  nurse"). `title_exceptions`: titles that always pass.
- `exclude_types`: `part-time`, `full-time`, `internship`, `seasonal`, `volunteer`, or a word their field uses. The last three are left out unless the user
  searches for them.
- `location_words`: towns they'd work in. Without it, the towns in `linkedin.searches`. A search with a distance accepts every town inside it.
  `strict_places`: true keeps to the list. `allow_remote`, `remote_country`: where they can legally work.
- `currency`, `pay_floor` (a year), `contracts.hourly_floor` (an hour, for contracts, and for every job when there is no `pay_floor`). `pay_ceiling` only
  if they want one. Many postings show no pay: they pass, with a flag.
  When one posting lists pay for several places, `pay_prefer_pattern` ("Ontario") and `pay_avoid_pattern` ("US locations") pick the right one.
- `contracts`: temporary, fixed-term, bank, casual and cover work: `allowed` or not, `min_months`, `contract_to_perm_only`.
- `exclude_companies`: the current employer, employers they never want. `include_companies`: only LinkedIn employers whose name has one of these words.
- `exclude_postings`: jobs already applied to, one "Employer | Job title | link" line each (the site's job number works too). That hides this one
  opening. Another one with the same title there comes with a Flag. No link or number? Write "Employer | Job title |": nothing is hidden, the Flag
  still comes. "Employer | Job title" without the last bar hides every job with that title there.

**What to be warned about** (a note on the pick, never a rejection)
- `max_office_days`, `years_experience`, and `watch_for`: words like "on-call", "travel", "nights". It removes nothing: when the ad breaks one of their hard
  no's, it is a SKIP in your list.
- `flag_companies`, `agency_words`.

**A local AI** (Ollama, LM Studio, Jan): `"local_ai": {"enabled": true, "about": "about.txt", "url": "http://localhost:11434", "model": "qwen3:8b"}`. It
reads each pick next to `<data>/about.txt` (who the user is, what they want and refuse) and puts its opinion on it. It never hides a job. Only the `model`
at `url` is asked: when one of the two is missing, or that model is gone, none is. Write the ones the user said yes to, or let `scanner/start.py` ask.

Version 1 called some of these `lane_title_words`, `stack_terms`, `core_terms`, `min_stack_hits` and `min_stack_hits_offtitle`. Those names still work.

Then run `<python> scanner/jobscan.py --check-config`. It names typing mistakes, missing values, example values that are still in, and settings that let
nothing through.

## 2. Test it (queues and sends nothing)

1. `<python> scanner/jobscan.py --dry --quick`: a minute or two.
2. `<python> scanner/jobscan.py --dry`: the full scan, 5 to 15 minutes. Run it in the background, tell the user, and watch the progress lines. The first
   scan looks a month back (`first_scan_days`). After that it is two days. What it can't open today, the next daily scans open. A `--dry` run remembers nothing, and writes and deletes only its own preview files.

A dry run writes `<data>/scan/out/preview-<date>.txt`. Beside it, `preview-<date>.ads.txt` has the full text of its picks (read them there: a test
fills no `scan/picks/`, and jobs still waiting from earlier scans have their text there already). `preview-<date>.jsonl.gz` keeps the postings it
opened, so that `--try` works at once. A real scan clears both after 30 days. Employers the user named come first, then permanent jobs in their town.
One employer gets at most half of a list while others have something too. Read it with the user:

- **SCAN PROBLEMS** first. "No matches" means nothing until these are gone.
- **Asks for** on each pick is the posting's own wording. When most picks ask for things the user doesn't have, change `keywords` and `wanted_titles`.
- **FEW JOBS?** names titles that came up a lot but aren't in `wanted_titles`. Ask which would suit, add those words and run it again.
- **MORE AT THE EMPLOYERS YOU NAMED** shows what else those have open under another title. At these employers a related title ("Program
  Coordinator" for an office assistant) needs only one of the user's skills to be a pick. The groups are in `scanner/engine/occupations.py`.
- **JUST MISSED** shows jobs that one setting kept out, with the reason. If the user would have wanted one, that setting is
  too strict. See the effect before you change it: `--try min_skills=2`.
- One reason threw out most listings: the digest says whether the searches or a setting is to blame. Fix that, and don't patch the scanner
  (AGENTS.md rule 12).

Screen each pick (`docs/05-jd-screen.md`). Set `scan: tested` in PROGRESS.md when the user is happy with the results. A day
without picks is a normal result, not a reason to write the email yourself (rule 11).

## 3. LinkedIn job alerts by email (recommended)

LinkedIn sends these for free, and reading them needs no searching. The user sets up 2 to 5 alerts on LinkedIn (Jobs,
search, then the alert switch, "daily", by email). Then pick how the scan reads them:

- **From the mailbox:** `"job_alerts": {"enabled": true}`. It uses the address in `email.from` and the app password that
  `tools/email_setup.py` saved. The mailbox is opened read only, only mail from LinkedIn's alert addresses is fetched, and
  nothing is marked as read. Ask the user before you turn this on.
  Alerts in a Gmail label or another folder: add `"folder": "Jobs"`.
- **From files:** `"job_alerts": {"enabled": true, "read_from": "folder"}`. Save alert emails as .eml or .txt in
  `<data>/scan/alerts/`. For mail that has no app password.

## 4. Employers' own job sites

Give the scan a name or a careers link, and it works out the rest:

`<python> scanner/jobscan.py --find-employer "Cleveland Clinic"`

A name is looked up in an open list of 210,000 employers. It prints each match, how many jobs are open there right now, and the line to add to `watchlist`.
Names repeat, so look at the jobs before you pick one. A link (`--find-employer https://www.example.com/careers`) finds employers that are not in the list.

It reads Greenhouse, Lever, Ashby, Workday, Oracle, SuccessFactors, SmartRecruiters, Workable, Recruitee, Teamtailor, Personio, Pinpoint, Breezy, Rippling,
BambooHR, GovernmentJobs (US cities, counties and states), AppliTrack (US and Canadian school districts) and any RSS feed of jobs. When a school listing
only names the school, add `"place": "Naperville, IL"` to its line. An employer on anything else: add its name to `linkedin.employers`.

## 5. Email

Pick a way in "The daily email" (`docs/09-tool-setup.md`). With the app password, `tools/email_setup.py --turn-on` sets `email.mode` to `smtp`, so
don't set it by hand. With Claude's mail connector, set it to `claude` after one approved run. `none` sends no email. `codex` no longer sends,
because Codex can't be held to sending only the list.

`"skip_empty": true` in the email block sends nothing on a day without news, but at least one email a week.

`none` with `"open_list": true` opens the list in the browser after a scheduled scan (Windows and Mac), which needs no email at all. `scanner/start.py`
sets it up this way.

`none` alone is digest only. The picks stay queued and come back in the next digest until the user has read them and you run
`<python> scanner/jobscan.py --mark-read-latest`.

Send one approved test and have the user confirm it arrived. With the app password, then run `<python> tools/email_setup.py --turn-on`. Record the
standing permission in `<data>/AUTHORIZATIONS.md`.

## 6. Schedule it, then prove it

**Windows:** `powershell -ExecutionPolicy Bypass -File scanner\install-task.ps1 -Time 07:00` registers "Job Search Assistant
- daily scan". It runs only while the PC is on and the user is signed in, and catches up if the PC was off or asleep.

**Mac:** `bash scanner/install-launchagent.sh 07:00` installs a launchd job. It catches up when the Mac wakes, and waits for the Wi-Fi first. A Mac that was
switched off skips that day. macOS may say that "bash" can run in the background: that is this search, so it stays on (System Settings, General, Login
Items & Extensions). After an update, the menu of `scanner/start.py` asks whether the search shall start the new copy (on Windows too). macOS blocks scheduled programs in
Downloads, Desktop, Documents and iCloud Drive: when the kit or the data folder is there, the script refuses and says what to move.

After days off, the next scan looks back further by itself (up to `catch_up_days`, normally 7). Once a week it also asks GitHub whether a newer version of
the kit is out, and the list says so (`"check_updates": false` turns that off). To update: download the kit again and replace the old kit folder.

Use this task (or the Mac launch agent), not your AI app's own scheduler or automations. An automation that asks the AI to
"do the job email" skips the send-unchanged and acknowledge steps (AGENTS.md rule 11).

Registering does not run the task. To prove it now, add `-RunNow` to the Windows command, or run
`bash scanner/install-launchagent.sh --run-now` on a Mac. Either starts one real run and SENDS A REAL EMAIL, so ask first.
Setup is done when an email from the scheduled run arrives and the user confirms it. Then set `email: verified <date>`.

## 7. Make it better (every week or two)

The scan keeps a log of every run: which search found what, and which setting decided on each job. It stays on the user's
computer, in `<data>/scan/log/`.

1. **Collect opinions.** The digest numbers its picks. When the user says what they think, keep it:
   `<python> scanner/jobscan.py --answer "1 yes" "2 no, too junior" "3 applied"`. For an older email add `--day 2027-02-09`.
2. **Read the report.** `<python> scanner/jobscan.py --insights` says whether the scan runs, which searches never give a
   pick, what the filters keep out, what the user liked, and which one-step changes would have added jobs.
3. **Try one change** on the postings of the last 30 days: `--try min_skills=2`, `--try title_exclude_words-=clerk`,
   `--try pay_floor=52000`. It lists the jobs that would come in and go out, and changes nothing.
4. **Change one thing**, with the user's yes, in `<data>/scanner-config.json`. Look again a week later.

## Everyday commands (the user can just ask)

| User says | You run |
|---|---|
| "Is my job email working?" | `<python> scanner/jobscan.py --status` |
| "Why am I not getting any jobs?" | `--status`, then `--insights` |
| "1 yes, 2 no, too junior" | `--answer "1 yes" "2 no, too junior"` |
| "Add this company" | `--find-employer "<name>"`, or a careers link |
| "Do I know anyone at Acme?" | `--who "Acme"` (needs LinkedIn's Connections.csv, `docs/08-outreach.md`) |
| "Run it now" | Windows: `powershell -ExecutionPolicy Bypass -File scanner\run.ps1` / Mac: `bash scanner/run.sh` |
| "Pause the daily scan" | Windows: `powershell -ExecutionPolicy Bypass -File scanner\install-task.ps1 -Uninstall` / Mac: `bash scanner/install-launchagent.sh --uninstall` (reinstall to resume) |
| "Change what it looks for" | `--try` the change, show the effect, edit the settings after their yes |
| "Something is broken" | `--status`, then `--bug-report`: facts for the maintainers with nothing personal in them |
| "Stop and remove everything" | uninstall the schedule, then `<python> tools/email_setup.py --remove` |

## LinkedIn search without the kit

`scanner/linkedin_jobs.py` works alone: one file, one command, no settings, no install, no AI plan. It prints text or JSON,
so any tool or model can use it. `<python> scanner/linkedin_jobs.py -h` shows how.
