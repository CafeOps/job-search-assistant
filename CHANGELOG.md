# Changelog

## 2.3.0 (December 2026)

The job search is a page in your browser now.

New:
- **A page instead of the black window.** Double-click **start** as before. Your questions, your jobs, your applications and the daily search are on one page in your own browser, on a phone-sized screen
  too, light or dark. It comes from your own computer, no other computer can open it, and it loads nothing from the internet: [how it is protected](SECURITY.md#the-page-in-your-browser).
- Each job has buttons: open the ad, good fit, not for me, I applied, copy for AI. Each answer can be taken back.
- What you typed stays on the page while the program runs, and a search can be stopped.
- The window still works: `py scanner/start.py --cli`.

Repaired:
- "You pay 35 for your background check" was shown as the pay of the job. It no longer is. And when an ad asks you for money, bank details or a copy of your ID, the job gets a warning. It goes by words, so it can't notice every such ad.
- "I applied" for a job without a link was confirmed, but not written down. Now it is. When a file can't be written, because Excel has it open or the disk is full, the program says so and puts back what was there.
- Half a character in a job title could end the whole search.
- After the computer slept for hours in the middle of a search, a second search could start beside it.

For people who read the code: the dense places are written out, with the same results. A style check and a test that clicks through the page in a real browser run with every change, and a Mac runs the tests before each release.

## 2.2.5 (December 2026)

A way in that needs nothing at all, and examples that sound like four different people.

New:
- **[Five prompts](prompts/1-resume.md)** to paste into any AI chat, on a phone or a computer: a resume or CV, a job ad, a cover letter, an interview, LinkedIn and messages. They were tried on a small, free
  kind of model with made-up people: a first resume stands there after three answers, and orders hidden in a job ad are not followed.
- The front page has three options now, from the least effort to the most: a prompt, the job search on your own computer, the whole job hunt with an AI app. It says where the search can't look, and why.
- A picture that shows the same person twice: what a chat often writes, and what comes out here.
- The greeting says that it asks LinkedIn about a place or employer you type. An AI that sets the kit up compares the ZIP's SHA-256 before it unzips.

What you may notice in your resume:
- A number that you didn't confirm now stops the page also in the headline, the summary, the line about the employer and the letter, and also when it is written as a word. Confirm it in NUMBERS.md
  or take it out. Dates, years at work, phone numbers, times and names like Windows 11 are no such numbers.
- A bullet may have two full lines. Nobody has to fill each line up to the right edge any more.
- The blind comparison hides more of who is who, asks the critic if something gave it away, and calls a small gap on everything a gap.

The example people:
- All four are new. They have their own words, their own kind of proof and the language of their place, and about two thirds of the lines have a number, like in real life. John Smith's gap between dental and medical
  billing is found in the check of the ad and answered in the interview sheet.
- They are made up, and AI readers judged them. The guide next to them says so.

## 2.2.4 (December 2026)

Another round of attacks by AI reviewers, on the places where a stranger's words, a stranger's address or a private file could do harm. Old settings and commands keep working.

What you may notice:
- The job list has one new line at the top: strangers wrote the titles and ads. In the text of the LinkedIn search, their words stand behind a `>`.
- A test run (`--dry`) changes nothing any more but its own preview files. The full ads of its picks are in `scan/out/preview-<date>.ads.txt`, and `--try` works right after it.
- The program says hello, and what it does, before it asks you about a folder.
- The one-line PowerShell start is gone from the front page. It worked like the lines that cheats send people. The three steps do the same.

Safer:
- **Private files:** the search for old resumes no longer opens files whose names say licence, certificate, transcript, portfolio, investments, 401k or the like, and stays out of a company's OneDrive or Dropbox also inside your own folders. A copy is refused when the file or
  its folder changed since the list. A PDF built to fill the memory can't do that any more.
- **Addresses:** one that leads into your own computer or network is refused also in disguise, like `Localhost`, `%4Cocalhost` or an old address inside a new one. The name is looked up once, every answer
  is checked, and only then does it connect. Words in an ad can't turn into a link of their own.
- **Ads and AI:** title, employer, place and pay are quoted as a stranger's words too, also for your local AI and for apps that use the search as a tool (MCP).
- **Daily email with Claude:** only a real mail tool and model name is accepted, and only that one tool is approved. A list counts as sent only when "SENT" is the last word of the answer. A stopped run
  leaves no copy of the email behind.
- **Passwords:** taking the email password out also removes the one of a separate mailbox for job alerts, looks if it is really gone, and says so when your computer refused. Menu 9 shows how, also when the
  daily email isn't on yet.
- **Your applications:** "1 applied" always means the list that you see, also when the daily search has made a newer one meanwhile.
- The daily run on a Mac no longer asks LinkedIn if the network is back, and the check of your computer leaves LinkedIn alone when you switched it off.

Your word counts:
- You can publish a resume that you approve without the blind comparison (`--user-approved`): it warns, and doesn't refuse. Your "finished as it is" no longer runs out after a week.
- The privacy page has two parts now: what the job search touches, and what an AI assistant touches.

Repaired: old resumes in PDF are recognised more often without extra programs. A place or employer that LinkedIn gave no answer for is asked again next time. Commands to paste work with `$`, `&`, brackets and quotes in a folder's name. A LibreOffice that hangs no longer stops the
resume builder, and a mistyped option is named instead of ignored.

## 2.2.3 (December 2026)

AI readers who had never seen the project read it a second time, and others compared [SECURITY.md](SECURITY.md) with the code, sentence by sentence. This is what they found.

- **Passwords:** `tools/email_setup.py --remove` also takes out the app passwords of addresses that you used before the current one, if you changed the address with this version
  or later. Did you change it earlier? Then delete the old entry in your computer's password store, or the app password at your mail provider.
- **How long things are kept:** each search also wrote a complete list of all jobs that it saw, and that one stayed for good. Now these lists and the messages of the daily
  run go after 30 days, also when nothing new was found. Your job lists stay.
- **Ads and AI:** in the text of the search, in saved ads, in the question for an AI chat (menu 7) and for apps that use the search as a tool (MCP), each line of an ad's text is quoted
  as a stranger's. So an ad can't pass its words off as ours. Files for other programs (JSON) say it once, at the top.
- **Commands to copy:** the lines for the email password also work in PowerShell and with a space in a folder's name. In menu 9, the daily email of a very old setup is no longer shown as off.
- Before you save the app password for the daily email, it says that this password opens your whole mailbox.
- SECURITY.md now also names employers' own websites and job feeds, and says exactly what is left of LinkedIn when you switch its search off. A few sentences elsewhere that
  promised too much now say what is true.

## 2.2.2 (December 2026)

For everybody who wants to check it before trusting it.

- GitHub builds the ZIP from the public code and signs it, so you don't have to take our word for what is in it. [SECURITY.md](SECURITY.md) says how to check yours.
- [SECURITY.md](SECURITY.md) also says how long everything is kept.
- The add-ons of the resume builder and the daily email come in [exact versions](tools/constraints.txt) that were tried, and not in whatever is newest that day.
  The same goes for the ready-made steps (actions) that GitHub builds and tests with.

## 2.2.1 (December 2026)

Mistakes that AI readers found, who had never seen the project before.

- Choose 9 in the menu: to remove everything, you look through your files first and delete the program after that. A very old copy keeps your files inside the
  program's folder, so the other order would have lost them.
- Choose 9 also says who else gets some of it: a cloud that copies the folder, the daily email, an AI app, an AI on another computer.
- Every download is the newest release, whose page shows the checksum. Before, the links led to the state of the day.
- [SECURITY.md](SECURITY.md) names the places that an AI assistant can look in for a thorough resume. The assistant names them to you first, too.
- The setup check never writes over a `SETUP.md` of your own.

## 2.2.0 (December 2026)

A round of hard questions: simulated readers (a skeptical engineer, a nervous job seeker, a career coach) and another company's AI model looked for what could go wrong.

### Safer
- [SECURITY.md](SECURITY.md) lists every website and folder that it opens, and there is a private form for security problems.
- The daily email can't be steered by words in a job ad: no AI reads the list on its way out. A link in a title can't replace the real link, and a file name with
  odd quotes can't run anything.
- Only public web addresses are opened, and each answer has a size limit. The search for old resumes stays inside your folders and leaves cloud-only files alone.
- **`-Mail codex` no longer sends the daily email.** Codex can't be held to sending only the list. Set up the app password with `tools/email_setup.py`.
- The daily email starts only after you said that the test arrived. A local AI is asked only if it is the one you said yes to.

### Nothing gets lost
- A file that is locked for a moment (OneDrive, a virus scanner) no longer counts as empty. Settings and lists are written in one go.
- Your files get their own folder, also when you name one like Documents. Choose 9 in the menu to see what it keeps and how to remove it.
- An offer, a test or an interview with a date that the tracker can't read is asked about, never skipped.

### Better lists, in more countries
- "Berlin, DE" is Germany and "Toronto, ON, CA" is Canada. Every EU country has its own money. Pay like "£300 p/d", "€15,5/hr" or "£30,000 FTE" for part-time
  work is read right.
- Two openings at one employer stay two, and one application hides one opening.
- Pay in German, French and Dutch ads is found too, kilometres stay kilometres, and "ja" is a yes.
- Before the first search you see your answers in plain words. A slip in the menu no longer ends it, and more job names are known.

### Better words
- Finished examples for an interview, LinkedIn, five messages and an offer. A browser chat starts with the first practice question, one at a time. For a new field:
  which old work counts.
- Resume numbers count only after your yes. A Word file you already have is checked for comments and tracked changes before an employer gets it.
- A letter is judged as a letter, and nobody is stuck because a picture tool is missing.
- A normal chat writes a CV too: a first version after four short questions.

## 2.1.0 (December 2026)

Tried out from start to finish by simulated job seekers in many trades, on Windows, with the AI model of an ordinary paid plan. These are the places where they got stuck.

### Resumes and letters that hold up
- **Four example resumes and two example letters** (`examples/benchmarks`) show how good "finished" looks: a first job, a hands-on trade, an office job and a
  change of field. `tools/compare.py` puts the draft next to the closest one, and a critic scores both without knowing whose they are. If the draft is
  behind, the AI asks for the missing facts and tries again, until it holds up or you say that this is all. A sentence copied from an example doesn't pass.
- **A page that is thin doesn't pass.** `tools/build_resume.py` ends with an error, and refuses `--publish`, when the page is under 85% full, when its bullets stop
  short of the right edge, when a line wraps or when a word stands alone. Space between the lines doesn't count as full: all layouts are tight. Everything true is on the page already? `--allow-short` takes a roomier layout.
- The AI asks with a list to tick: people remember what they did when they see it.
- A stronger look: 41 to 45 close lines, the employer on its own line, one line that says how big the place is, results in bold (`**like this**` in resume.md), projects. Cover letters match: `--letter`.

### Better first lists
- The search uses your town, not the whole region around it. "Houston, TX" is understood, and "New York" means the city. Titles that you typed come first,
  before other jobs at an employer you like.
- Few jobs? The list says which other titles came up often, and searches again when you say yes.
- Answer the way you talk: "5 too far", "1 and 3 yes", "2 already applied". "No nights" and "staffing agencies" do what they say. Warnings also show in
  the short list.
- The list in your browser is easier to read: one box for each job, light or dark like your computer.
- The first scan looks 30 days back. An AI can read the full ads after a test run.

### Fewer clicks and questions
- One command sets everything up, in the folder you opened. "Continue" works from there. With "All of it", jobs come first.
- The start of the day puts interviews, offers and deadlines first.
- Text in an ad that is aimed at an AI is shown to you, and not followed.
- Google Antigravity is tested from start to finish, next to ChatGPT (Codex) and Claude (Code).
- No Word on Windows? LibreOffice makes the PDF, also when it is only in its usual folder.

### On a Mac
- Tried on real Macs, from the ZIP to the list that opens by itself, with the Python from python.org, Homebrew's and Apple's.
- After an update the daily search no longer dies without a word: the menu sees that it still starts the copy before, and Enter switches it over (on Windows
  too). The status says so as well, also when the Mac let go of it.
- It waits for the Wi-Fi after the Mac wakes up, uses the Python that the menu runs with, and says why "bash" shows up in the background items.
- Email and resumes also work with Homebrew's Python, and with the one that belongs to Linux: both refuse a plain `pip install`.

## 2.0.0 (December 2026)

For everyone now: any kind of work, with or without an AI. Your settings file, your job-hunt folder and your schedule keep working: download the
kit again, replace the old kit folder, and run `py scanner/jobscan.py --check-config`.

### Start in minutes, without an AI
- `start.bat` (Mac and Linux: `scanner/start.py`) asks a few plain questions and shows the first jobs a few minutes later. Then it is a small menu.
- It finds a local AI (Ollama, LM Studio, Jan, llama.cpp) by itself and lets it read each job and say why it fits. It never hides a job.
- The list opens in your browser, with links to click. Every day by itself if you like. A day without news stays quiet, a week without news doesn't,
  so you know that it still runs. On a Mac it says so when the kit sits where macOS blocks daily programs, like Downloads, and how to move it.
- **Any AI chat, free ones too:** a menu choice turns one job from the list, or any LinkedIn link, and what you said about yourself into a question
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
