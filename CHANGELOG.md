# Changelog

## 2.0.0 (December 2026)

For everyone now: any kind of work, with or without an AI. Your settings file, your job-hunt folder and your schedule keep working: download the
kit again, replace the old kit folder, and run `py scanner/jobscan.py --check-config`.

### Start in minutes, without an AI
- `start.bat` (Mac and Linux: `scanner/start.py`) asks a few plain questions and shows the first jobs a few minutes later. Then it is a small menu.
- It finds a local AI (Ollama, LM Studio, Jan, llama.cpp) by itself and lets it read each job and say why it fits. It never hides a job.
- The list opens in your browser, with links to click. Every day by itself if you like. A day without news stays quiet, a week without news doesn't,
  so you know that it still runs. On a Mac it says so when the kit sits where macOS blocks daily programs, like Downloads, and how to move it.
- **Any AI chat, also a free one:** a menu choice turns one job from the list, or any LinkedIn link, and what you said about yourself into a question
  you can paste.
- No favourite employers? Type your town and pick from the ones with that name.
- Once a week it looks for a newer version of the kit and tells you.
- Ready settings for fourteen kinds of work in `examples/searches`. Skills are optional.
- Settings have plain names: `wanted_titles`, `skills`, `must_mention`, `min_skills`, `min_skills_other_titles`. The old names still work.

### Finds more real jobs
- **Employers by name:** `--find-employer "Cleveland Clinic"` looks it up in an open list of 210,000, and the scan can read the job sites of
  80,000 of them. A careers link works too.
- **Seventeen job systems** and RSS feeds instead of four, among them the ones that hospitals, hotels, cities, counties and school districts use.
- **Official job services:** Job Bank (Canada), NHS Jobs, Teaching Vacancies (England).
- **Employers you named get half of the reading time:** a related title with one of your skills is enough there, a hospital that writes "Main
  Hospital Building" instead of a town is opened anyway, and the list shows what else is close.
- **LinkedIn by employer** (`linkedin.employers`), and from LinkedIn's own alert emails (`job_alerts`), read only, if you turn it on.
- LinkedIn gives 60 jobs per request instead of 10. It is read every 5 seconds, with longer waits when it refuses. In our test 47 of 48 pages opened
  that way.
- The first scan looks two weeks back, a new employer a month. LinkedIn shows the 60 jobs it likes best, so the first scan also asks for the newest
  ones. After that, each source continues from its own last good day.

### Stops losing good jobs
- Every town inside your distance counts, not only the ones you listed. On the employers' own sites a town counts once LinkedIn found work there
  within your distance.
- "Remote" is what the posting says. LinkedIn's own remote filter no longer does anything.
- Everyday answers work: "nurses", "cleaning jobs", "admin", "cook/chef", "1 hour", "full-time or part-time", "only remote", "550 a week", a plain "no".
  Skipping "manager" also skips "office manager". A warning about "nights" also sees "night shift" and "overnight".
- "2 days a week in the office" is no longer read as weekly pay. That turned a $90,000 salary into $4.7 million and hid the job.
- Pay is read right for part-time hours, `30,000pa`, `59 500 $`, `15,50`, single figures, other currencies, and next to a bonus or a night premium.
- "Staff" in "staff nurse" is not a level. A posting that says "we are looking for a nurse" counts, whatever its title.
- Ten openings with one title at one hospital are ten jobs. A repost is recognised by its text.
- What a scan had no time to open, the next ones open. A site that fails halfway keeps what it gave, and a site that changed says so.
- After you change what you look for, or where, it looks two weeks back again.
- Bank, casual, supply and cover work is recognised as temporary. "Contract administrator" is not.

### Shows why, and learns
- Employers you named come first, then permanent jobs in your own town. No employer gets more than half of a list while others have something too.
- Each pick shows what the posting **asks for**, how old it is and how many people applied.
- The digest shows what just missed and which setting kept it out.
- *How is my search doing* in the start menu says it in the words of your own answers, and a "yes" loosens one that is too tight.
- `--insights` explains the log, `--answer "1 yes" "2 no, too junior"` adds your opinion, `--try min_skills=2` shows what a change would have done to last
  month's jobs. Once a week the email says what would make the list better, and never argues with what you ruled out on purpose.
- `--check-config` finds mistakes in the settings. `--bug-report` holds nothing personal.
- A failed email says so in the next digest and in `--status`. `email.skip_empty` keeps quiet days quiet.

### For local AIs
- `linkedin_jobs.py` works alone: one file, no install. It is also a tool for LM Studio, Jan and similar apps (`--mcp-config`).
- `rate_jobs.py` lets a local model say which jobs fit, and checks that the words it quotes are really in the posting.

### Resume, LinkedIn and applications
- The guide for LinkedIn and other public pages now covers what counts most, what stays off the page, the switches that tell your network, the order to
  change things in, and how to look at the page as a stranger. The AI drafts and you paste.
- Your approved resume stays put. A new build is a draft until you approve it (`--publish`).
- A4 paper. Years without months. A short honest page is fine.
- Every number in a bullet is compared with your confirmed list, and shown when it was confirmed for something else.
- `tools/pipeline.py`: what is due today, and whether your applications get answers. `--who "Acme"`: people you know there.
- The search for old documents never opens files named like pay slips, tax or medical papers, however they are written (`2025_W-2.pdf`), and stays out
  of work storage. It does find `JohnCV.pdf`.
- The resume check knows 401(k), 1099 forms and Windows 11, and shows numbers in names so an invented count can't hide there.
- The setup starts with four plain choices and reads one guide at a time. The example person is now an office administrator.

### Changed behaviour to know about
- `sleep_seconds` under 5 is treated as 5. `linkedin.pages` still counts pages of 10, and one request now brings 6 of them.
- An employer in `exclude_postings` has to match the whole name (Inc., Ltd. and the like don't matter).
- A short contract that can turn permanent is shown with a note, no longer without one.
- `min_skills` is 3 when it isn't set (it was 4, and the guide said 3).

MIT license.

## 1.0 (November 2026)

First public version.
