<p><a href="https://github.com/CafeOps/job-search-assistant"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg"><img src="docs/assets/banner-light.svg" width="520" alt="Job Search Assistant. Find jobs and write your resume, for any trade."></picture></a></p>
<p><a href="https://github.com/CafeOps/job-search-assistant/actions/workflows/tests.yml"><img src="https://github.com/CafeOps/job-search-assistant/actions/workflows/tests.yml/badge.svg?branch=main" alt="Tests"></a> <a href="docs/architecture.md"><img src="docs/assets/badge-search.svg" alt="The job search needs Python 3.9 or newer and nothing else"></a> <a href="LICENSE"><img src="docs/assets/badge-license.svg" alt="MIT license"></a> <a href="#option-1-just-find-me-jobs"><img src="docs/assets/badge-systems.svg" alt="Runs on Windows, macOS and Linux"></a></p>

Built from real job searches, to fix what AI chats get wrong on their own: made-up claims, robotic resumes and jobs that don't fit.
- **Just want jobs?** [Option 1](#option-1-just-find-me-jobs) finds ones that fit you and opens them in your browser. Free, no AI, no account.
- **Want help with the rest too?** In [option 2](#option-2-point-an-ai-at-this-for-the-whole-job-hunt) an AI app like ChatGPT, Claude or Google Antigravity works through it with you: resume, LinkedIn, applications, interviews. You need an account there, and that company sees what you tell it.

You need a computer for both.

**Example:** the job list and the resume of a made-up office administrator, made with this kit ([whole page](examples/john-smith/preview/page-1.png)). More pages: [first job](examples/benchmarks/first-job/preview/page-1.png), [factory engineer](examples/benchmarks/hands-on/preview/page-1.png), [new field](examples/benchmarks/new-field/preview/page-1.png).

<p><a href="examples/john-smith/sample-digest.txt"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/jobs-dark.png"><img src="docs/assets/jobs-light.png" width="400" alt="The job list in a browser: titles to click, with place, pay and what matches"></picture></a> <a href="examples/john-smith/preview/page-1.png"><img src="docs/assets/resume.png" width="400" alt="The upper part of a finished one-page resume"></a></p>

## Option 1: Just find me jobs
Works without an AI. A free AI chat or a local AI can give you a second opinion on each job.

1. **Install Python** (free). At [python.org](https://www.python.org/downloads/), click the yellow button, open the file, click **Install**. If a black window asks questions, press Enter. They are only about Python's settings.
2. **[Download the ZIP](https://github.com/CafeOps/job-search-assistant/archive/refs/heads/main.zip)**, then unzip it (Windows: right-click, **Extract All**).
3. **Start it.**
   - **Windows:** Open the unzipped folder and double-click **start** (or **start.bat**). If Windows warns you about start.bat, click **More info**, then **Run anyway**. It warns about every file it doesn't know.
   - **Mac or Linux:** Open **Terminal** (Mac: Command + Space, type Terminal, Enter), paste this and press Enter. If your Mac asks for access to Downloads, say yes: the kit is in there. Folder somewhere else? Move it there.
     ```
     cd ~/Downloads/job-search-assistant-main && python3 scanner/start.py
     ```

Answer a few questions. A few minutes later your jobs open in your browser, with links to click. Start it again any time: new jobs, a daily search, or copy a job into any AI chat.

## Option 2: Point an AI at this for the whole job hunt
The AI asks you questions and does the work with you. It applies and writes to nobody without your OK. Plan an hour or two for a full resume and profile, like with a career coach: it asks tough questions, you bring the facts.

**Go from start to finish, or take just one part and skip the rest:** only jobs, the resume, LinkedIn, cover letters or interview practice.
- **Work out what you want:** jobs, city, remote or hybrid, travel, lowest pay, deal-breakers
- **Collect what you did** in past jobs. It asks for the facts and makes nothing up
- **Write a one-page resume** for the work you want, and a letter for each job, both compared with [example pages](examples/benchmarks)
- **Bring your LinkedIn** and other public pages in line with it
- **Look for new jobs every day,** and check each ad before you spend an evening on it
- **Prepare the rest with you:** applications, replies to recruiters, offers, interview practice

**Bring your own AI.** One that can work with your files does all of it: ChatGPT (Codex), Claude (Code) and [Google Antigravity](https://antigravity.google) (the app or `agy`, which replaced Gemini CLI) are tested. Cursor and others should do it too. For coaching, writing and interview practice, a plain browser chat (ChatGPT, Claude, Gemini) is enough: give it the link to this page. With an app, it goes like this:
1. Install the [ChatGPT](https://chatgpt.com/download/), [Claude](https://claude.com/download) or [Google Antigravity](https://antigravity.google/download) app on your computer and sign in.
2. On the left, click **Codex** (ChatGPT, limited on the free plan), **Code** (Claude, paid plans only) or **New Project** (Antigravity, limited on the free plan).
3. Click the model's name near the message box. Pick the strongest model your plan has, and set effort / thinking level to **High**. The fast ones tend to skip steps.
4. Paste this. If it asks for a folder, make a new folder like **Job Hunt** in your user folder (or Desktop).
   ```text
   Download this and unzip it in my user folder:
   https://github.com/CafeOps/job-search-assistant/archive/refs/heads/main.zip
   Read AGENTS.md in it, then set it up for me.
   Ask me only for personal answers and approvals.
   ```
5. Claude often asks "Allow?". **Accept edits** instead of **Manual** (under the message box) lets it change files in this folder without asking. It still asks before other steps.
6. Next time, open the same folder and type "continue".

## Where it looks for jobs
- LinkedIn's public pages, in most countries, without logging in
- Job Bank (Canada), NHS Jobs and Teaching Vacancies (England)
- The job pages of employers you name, like Cleveland Clinic or Home Depot

## Good to know
- Free to use, change and share ([MIT license](LICENSE)). No telemetry. [What it reads, keeps and never does](SECURITY.md)
- More than 350 automatic tests run on Windows and Linux with every change, and regularly on real Macs ([results](https://github.com/CafeOps/job-search-assistant/actions), [how it is built](docs/architecture.md))
- Option 1 needs no passwords and keeps your answers on your computer
- Limits: job ads in English, and only while your computer is on. What it could not read is listed, not hidden

## More, if you want it

Click a line to open it.

<details>
<summary><b>Stuck? Tips and quick fixes</b></summary>

- **Is it safe?** Option 1 reads public job pages and needs no passwords, and all of its code is on this page for anyone to check.
  [SECURITY.md](SECURITY.md) says what it reads, and what it never does.
- **Windows warns you, and there is no "Run anyway"?** Right-click the ZIP file you downloaded, choose **Properties**, tick **Unblock**, click **OK**, and
  unzip it again.
- **It says Python is missing?** Do step 1, close that window, open a new one and start it again. A Mac may offer "command line developer tools"
  instead: click Cancel, the Python from step 1 is newer and much smaller.
- **Is it slow?** The first list takes three to eight minutes. LinkedIn turns fast readers away, so going slowly finds you more jobs.
- **Not enough jobs?** Choose *how is my search doing* in the menu. It shows which of your answers hide good jobs, and changes one when you say yes.
- **Wrong jobs?** After a list, type what you think, like "1 yes, 2 no, too junior". The next lists get better.
- **Every day by itself:** choose it in the menu. New jobs open on your screen (on Linux it gives you a line to add). After days off it looks back further.
  On a Mac, first move the folder from Downloads to your home folder, because macOS blocks daily programs in Downloads. Then start it with
  `cd ~/job-search-assistant-main && python3 scanner/start.py`.
- **By email instead:** [docs/09-tool-setup.md](docs/09-tool-setup.md). It needs an address that can make an "app password", like Gmail, Yahoo or iCloud.
- **Ask an AI about a job:** choose *ask any AI about a job* and type its number. The ad, what you said about yourself and four questions (should I
  apply, what do I have and miss, what to find out first, a cover letter) are copied. Paste them in any AI chat. On Linux they land in a file.
- **More places to look:** it reads the job pages of employers on 17 hiring systems, like Workday, Greenhouse and Lever. Instead of a name you can also paste a careers link or an RSS feed. And it can read
  LinkedIn's own alert emails, if you want that ([docs/06-daily-scan.md](docs/06-daily-scan.md)).
- **Ready-made settings** for fourteen kinds of work, from nurse and electrician to finance, IT support, teaching and a first job: [examples/searches](examples/searches).
- **Remove it?** In the menu, choose the daily search and type *stop*. Then delete the unzipped folder and the folder with your answers (it was named at the first start).
  Only a small settings file with that folder's name stays.
- **A new version?** It checks once a week and tells you. Download the ZIP again (on a Mac, put the old folder in the Trash first, and the new one in its place). Your answers and lists
  are in their own folder, so they stay. Is the daily search on? The new copy asks whether it shall take over: press Enter.

</details>

<details>
<summary><b>How it goes, from start to finish</b></summary>

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 24, "rankSpacing": 30}}}%%
flowchart TD
    s(["Where are you now?"])
    s -- "I just want jobs" --> a1
    s -- "I have no resume yet" --> b1
    s -- "My resume is old" --> c1
    a1["Option 1, no AI: install Python, start it"] --> a2["Answer a few questions"] --> a3["Real jobs open in your browser"] --> a4(["New ones every day, if you like"])
    b1["Option 2: point the AI at this page"] --> b2["Say what you want: jobs, place, pay"] --> b3["A tick list finds good work you forgot about"] --> b4["Only your facts, on one full page"] --> b5["Compared blind with an example page"] --> b6(["LinkedIn, daily jobs, interview practice"])
    c1["Option 2: point the AI at this page and your files"] --> c2["Every old claim checked with you"] --> c3["Rewritten: one line, one proof"] --> c4["Compared blind with the closest example"] --> c5["LinkedIn made to match"] --> c6(["Ads checked, applications, recruiters, offers"])
```

</details>

<details>
<summary><b>Using a local AI (Ollama, LM Studio, Jan)</b></summary>

Start Ollama, LM Studio, Jan or llama.cpp with a model (in LM Studio also switch on its local server), then do option 1. It finds your AI by itself, tells you
which model it found, and asks if that one may read each job and say why it fits you. A bigger model judges better.
What it knows about you is in `about.txt`, on your computer.

On Windows, one line does steps 2 and 3 for you. Open PowerShell and paste it:

```powershell
irm https://github.com/CafeOps/job-search-assistant/archive/main.zip -OutFile jobs.zip; Expand-Archive jobs.zip . -Force; .\job-search-assistant-main\start.bat
```

It needs Python (step 1) and tells you when that is missing. Next time, double-click **start.bat** in the folder `job-search-assistant-main` that it made.

**Can your AI run commands?** Then it can also do the whole search itself, without the steps above. Paste this into it:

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

**Does your app support MCP?** `py scanner/linkedin_jobs.py --mcp-config` prints what to paste into its MCP settings. Your AI can then search by itself.

**Want option 2 on your own model?** `ollama launch claude` or `ollama launch codex` starts it. This is experimental: it takes a big model, and small ones
skip steps. Google Antigravity (`agy`) is tested too. Other assistants that can run commands should work: Cursor, or Gemini CLI, which now needs a paid API key.

</details>

<details>
<summary><b>Only the LinkedIn search, and other commands</b></summary>

**One file, no account, nothing to install but Python.** Save
[linkedin_jobs.py](https://raw.githubusercontent.com/CafeOps/job-search-assistant/main/scanner/linkedin_jobs.py) (right-click, Save link as) in your
Downloads folder. Windows: press Start, type `powershell`, press Enter, then type these two lines. On a Mac use Terminal and `python3` instead of `py`.

```
cd Downloads
py linkedin_jobs.py nurse --location "Leeds, England" --read 5 --out jobs.txt
```

Open `jobs.txt`, or paste it into any AI chat and ask which jobs fit you. `py linkedin_jobs.py --help` shows the rest, like `--company "Mayo Clinic"`,
`--remote`, `--hours 336` (two weeks) and `--must forklift`.

With a local AI, [rate_jobs.py](https://raw.githubusercontent.com/CafeOps/job-search-assistant/main/scanner/rate_jobs.py) does the asking: it checks that the
words the model quotes are really in the posting.

**Something broke?** In the folder you unzipped, `py scanner/jobscan.py --status` says what, and `py scanner/jobscan.py --bug-report` makes a report with
nothing personal in it. Send it in at [Issues](https://github.com/CafeOps/job-search-assistant/issues).

</details>

<details>
<summary><b>For developers</b></summary>

The job search needs Python 3.9 or newer and nothing else. The resume builder also uses python-docx, pypdf, pypdfium2 and Pillow. [`docs/architecture.md`](docs/architecture.md) explains the modules, the tests (none needs the internet) and how
to add a job site in one file. [`CONTRIBUTING.md`](CONTRIBUTING.md) says how to add a trade in one line.
[`AGENTS.md`](AGENTS.md) is where an AI starts, and [`CHANGELOG.md`](CHANGELOG.md) says what changed. [MIT license](LICENSE).

</details>

<sub>Useful? A star helps others find it. Something wrong or missing? [Open an issue](https://github.com/CafeOps/job-search-assistant/issues/new/choose). Made at [Horse Laboratories](https://github.com/CafeOps).</sub>
