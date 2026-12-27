# Job Search Assistant

Real jobs that fit you, a few minutes from now. For any kind of work, free, on your own computer, **with or without an AI**.

What you get looks like this (a real search for a made-up cook in Halifax, employers' names changed):

```text
Job scan 2026-12-27: 8 picks.

1. Grill Cook - Harbour Catering
Where: Halifax, Nova Scotia, Canada
Posted: 2026-12-16 (1 week ago, Be among the first 25 applicants)
Asks for: Must be able to acquire food safety certification

2. Cook, Part-Time, Permanent - Lakeside Retirement Living
Pay: $19.67 to $22.72 an hour
Asks for: Minimum of 2 years of experience in a high-volume kitchen | A high-school diploma or a GED

3. Line cook - Corner Dessert Bar
Posted: 2026-12-26  (source: canada-job-bank)
Pay: $39,520 a year (listed as $19.00 hourly)
Flag: Mentions: weekends.
```

## Start

| You have | Do this | You get |
|---|---|---|
| **No AI** | [answer a few questions](#no-ai) | jobs that fit, every day if you like |
| **A free AI chat** (ChatGPT, Claude, Gemini) | [the same](#no-ai) | the same, and for any job a ready question to paste in your chat |
| **A local AI** (Ollama, LM Studio, Jan) | [paste one line](#a-local-ai) | the same, and your AI reads each job and says why it fits |
| **Codex** (paid ChatGPT) or **Claude Code** (paid Claude) | [paste one message](#codex-or-claude-code) | all of it: jobs, resume, applications, interview practice |
| Only want to search LinkedIn | [one file, one command](#only-the-linkedin-search) | a list for you, or for any AI chat |

### No AI

1. Get [Python](https://www.python.org/downloads/) (the big yellow button, nothing to tick). Macs and most Linux computers can ask you to install it the
   first time you type `python3`.
2. On this page click the green **Code** button, then **Download ZIP**. Unzip it.
3. **Windows:** double-click `start.bat`. If Windows warns you: More info, Run anyway.
   **Mac and Linux:** open Terminal, type `python3 ` with a space after it, drag the file `start.py` from the `scanner` folder into the window, press Enter.

It asks what you do, where, and what you'd never take. The first list comes three to eight minutes later. The list also opens in your browser, with links to
click. Next time you get a small menu: new jobs, the last list, change an answer, how is my search doing, look every day by itself, my applications.

**Any AI chat, also a free one:** choose *ask any AI about a job* and the number of a job. The ad, what you said about yourself and four questions
(should I apply, what do I have and miss, what to find out first, a cover letter) land on your clipboard, on Linux in a file. Paste that in your chat.

### A local AI

Start Ollama, LM Studio, Jan or llama.cpp with a model (in LM Studio also switch on its local server). On Windows, open PowerShell and paste this line:

```powershell
irm https://github.com/CafeOps/job-search-assistant/archive/main.zip -OutFile jobs.zip; Expand-Archive jobs.zip . -Force; .\job-search-assistant-main\start.bat
```

It asks a few questions, finds your AI by itself, and your AI reads each job and says why it fits. It needs Python and tells you when that is missing.
What it knows about you is in `about.txt`, on your computer. On a Mac or Linux: the [steps above](#no-ai).

**Can your AI run commands?** Then it can do the whole search. Paste this into it:

```text
Help me find a job with this free tool: https://github.com/CafeOps/job-search-assistant

First ask me which jobs I want, which city, and what experience I have. Then run these with my answers filled in
(on a Mac or Linux: curl -O and python3):

irm https://raw.githubusercontent.com/CafeOps/job-search-assistant/main/scanner/linkedin_jobs.py -OutFile linkedin_jobs.py
py linkedin_jobs.py "office administrator" --location "Chicago, Illinois, United States" --hours 336

Pick the 5 titles that fit me best and open them (takes a minute):

py linkedin_jobs.py --job LINK1 --job LINK2 --job LINK3 --job LINK4 --job LINK5

Then show me those 5, best first: title, company, pay, why it fits, what I'm missing, link. Only use what the script
printed. Don't open LinkedIn yourself, it blocks AI tools.
```

Apps with MCP support can use the search as a tool instead: `py scanner/linkedin_jobs.py --mcp-config` prints what to paste into the app's MCP settings.

Want the whole assistant (resume, applications) without a paid plan? `ollama launch claude` or `ollama launch codex` starts one on your own model. This is
experimental: it takes a big model, and small ones skip steps.

### Codex or Claude Code

Open Codex or Claude Code (the **Code** tab in the Claude desktop app), start a new session and paste this:

> Download https://github.com/CafeOps/job-search-assistant and set it up for me. Read its AGENTS.md first.
> Do the computer setup yourself. Ask me only for personal answers, sign-ins and approvals.

It asks what would help most: find jobs, improve your resume, help with one application, or all of it. Next time, open the same folder in the app and say
"continue". Other assistants that can run commands (Gemini CLI, Cursor and others) should work too. The normal ChatGPT and Claude chat windows can't
run programs on your computer: for those, use [the start script](#no-ai) and *ask any AI about a job*.

### Only the LinkedIn search

One file, no account, nothing to install but Python. Save
[linkedin_jobs.py](https://raw.githubusercontent.com/CafeOps/job-search-assistant/main/scanner/linkedin_jobs.py) (right-click, Save link as) in your
Downloads folder. Windows: press Start, type `powershell`, press Enter, then type these two lines. On a Mac use Terminal and `python3` instead of `py`.

```
cd Downloads
py linkedin_jobs.py nurse --location "Leeds, England" --read 5 --out jobs.txt
```

Open `jobs.txt`, or paste it into any AI chat and ask which jobs fit you. With a local AI,
[rate_jobs.py](https://raw.githubusercontent.com/CafeOps/job-search-assistant/main/scanner/rate_jobs.py) does the asking: it checks that the words
the model quotes are really in the posting.

## Where the jobs come from

- **LinkedIn**, without your account, and LinkedIn's own alert emails if you want
- **Official job services:** Job Bank (Canada), NHS Jobs and Teaching Vacancies (England)
- **Employers' own sites:** type a name like "Cleveland Clinic", "Appleton Area School District" or "Home Depot". It looks them up in an open list of
  210,000 employers and can read the job sites of 80,000 of them: hospitals, cities, school districts, hotels, shops, offices. No idea who? Type your
  town: "Houston" shows Houston ISD and Houston Methodist. A careers link or an RSS feed works too

## What it does

- **Says why:** what each job pays and asks for, what to check first, and which jobs just missed because of one setting
- **Learns:** say "1 yes, 2 no, too junior". It keeps track of which searches work, shows which of your answers hide good jobs, and can loosen your pay
  or skill rule when you say yes
- **Every day by itself, if you want:** new jobs open on your screen (Windows and Mac), or come by email
- **With Codex or Claude Code also:** rebuilds your resume from an interview with only true claims, says APPLY or SKIP on any posting, fills in applications
  (you approve every submit), and keeps track of what's due and who you know at a company

Ready-made settings for fourteen kinds of work, from nurse and electrician to finance, IT support, teaching and a first job, are in
[examples/searches](examples/searches).

## Good to know

- Your answers and lists stay in a folder you choose. Downloading the kit again never touches it. More in [SECURITY.md](SECURITY.md).
- It reads LinkedIn slowly on purpose: in a hurry you get fewer jobs, not more.
- It understands ads in English. It finds ads in other languages too, but may miss their pay and requirements.
- The daily scan runs on your computer, so only while it's on. After days off it looks back further by itself.
- The email needs an address that can make an "app password", like Gmail, Yahoo or iCloud. Without one, the list opens on your screen.
- Job sites change. Once a week it looks here for a newer version and tells you.
- Something broke? `--status` and `--bug-report` say what, and the bug report has nothing personal in it.
- To share the kit, send the link to this page.

## For developers

Python 3.9+ and nothing else, with tests on Windows, Mac and Linux. [`docs/architecture.md`](docs/architecture.md) shows how to add a job site in one file.
Know a trade well? One line in [`occupations.py`](scanner/engine/occupations.py) helps everyone who does that work.
[`AGENTS.md`](AGENTS.md) is where an AI starts, and [`CHANGELOG.md`](CHANGELOG.md) says what changed. [MIT license](LICENSE).
