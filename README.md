# Job Search Assistant

**A free one-stop job-search system, for any trade.**
- **Just want jobs?** Get real ones that fit you, opened in your browser. No AI needed. Take option 1.
- **Want the whole thing?** Point the ChatGPT or Claude app at this page, and it takes you through your job search step by step. Take option 2.

## Option 1: Just find me jobs
The easiest. Works with no AI, with a free AI chat (ChatGPT, Claude, Gemini), or with a local AI (see below).

1. **Install Python** (free). At [python.org](https://www.python.org/downloads/), click the yellow button, open the file, click **Install**. If a black window asks questions, press Enter.
2. **[Click here to download the ZIP](https://github.com/CafeOps/job-search-assistant/archive/refs/heads/main.zip)**, then unzip it (Windows: right-click, **Extract All**).
3. **Start it.**
   - **Windows:** Open the unzipped folder and double-click **start** (or **start.bat**). If Windows pops up a warning, click **More info**, then **Run anyway**.
   - **Mac:** Open **Terminal** (Command + Space, type Terminal, Enter), paste this and press Enter. If your Mac asks for access, say yes. Folder not in Downloads? Move it there.
     ```
     cd ~/Downloads/job-search-assistant-main && python3 scanner/start.py
     ```

Answer a few questions. A few minutes later your jobs open in your browser, with links to click. Start it again any time: new jobs, a daily search, or copy a job into any AI chat.

## Option 2: Point an AI at this for the whole job hunt
The AI asks you questions, does the work with you, and sends nothing without your OK. Plan an hour or two for a full resume and profile, like with a career coach: it asks tough questions, you bring the real facts.
- **Work out what you want:** jobs, city, remote or hybrid, travel, lowest pay, deal-breakers
- **Collect your real success stories** from past jobs, never made up
- **Build a clean, honest resume** for the work you want, and cover letters fitted to each job, both checked against proven examples
- **Tighten your LinkedIn** and other public pages, so they match your resume
- **Look for real jobs every day,** and check each ad before you waste an evening on it
- **Handle the rest:** applications, recruiters, offers, interview practice

1. Install the [ChatGPT](https://chatgpt.com/download/) or [Claude](https://claude.com/download) app on your computer and sign in.
2. On the left, click **Codex** (ChatGPT, limited on the free plan) or **Code** (Claude, paid plans only).
3. Click the model's name near the message box. Pick the strongest model your plan has and set the effort to **High**: fast ones cut corners and miss weak writing.
4. Paste this. If it asks for a folder, make a new folder like **Job Hunt** in your user folder (or Desktop).
   ```text
   Download https://github.com/CafeOps/job-search-assistant/archive/refs/heads/main.zip and unzip it in my user folder.
   Read AGENTS.md in it, then set it up for me. Ask me only for personal answers, sign-ins and approvals.
   ```
5. Claude asks "Allow?" a lot. For fewer clicks, change **Manual** under the message box to **Accept edits**.
6. Next time, open the same folder and type "continue".

## What the job list looks like
Two of the 8 jobs it found for a cook in Halifax (employers' names changed):
> **Grill Cook - Harbour Catering**\
> Asks for: Must be able to acquire food safety certification
>
> **Line cook - Corner Dessert Bar**\
> Pay: $39,520 a year (listed as $19.00 hourly)\
> Flag: Mentions: weekends.

## Where it looks for jobs
- LinkedIn, in most countries, without logging in
- Job Bank (Canada), NHS Jobs and Teaching Vacancies (England)
- Companies you name, like Cleveland Clinic or Home Depot
- Employers named after your town, like Houston Methodist

## Good to know
- Free to use and share ([MIT license](LICENSE))
- Option 1 needs no passwords and keeps your answers on your computer
- Made for job ads in English
- Only looks while your computer is on

## More, if you want it

Click a line to open it.

<details>
<summary><b>Stuck? Tips and quick fixes</b></summary>

- **Is it safe?** Option 1 reads public job pages and needs no passwords, and all of its code is on this page for anyone to check.
  [SECURITY.md](SECURITY.md) says what it reads, and what it never does.
- **Windows warns you, and there is no "Run anyway"?** Right-click the ZIP file you downloaded, choose **Properties**, tick **Unblock**, click **OK**, and
  unzip it again.
- **It says Python is missing?** Do step 1, then start it again. On a Mac or Linux, typing `python3` in Terminal can also offer to install it.
- **Is it slow?** The first list takes three to eight minutes. LinkedIn turns fast readers away, so going slowly finds you more jobs.
- **Not enough jobs?** Choose *how is my search doing* in the menu. It shows which of your answers hide good jobs, and changes one when you say yes.
- **Wrong jobs?** After a list, type what you think, like "1 yes, 2 no, too junior". The next lists get better.
- **Every day by itself:** choose it in the menu. New jobs open on your screen (on Linux it gives you a line to add). After days off it looks back further.
  On a Mac, first move the folder from Downloads to your home folder, because macOS blocks daily programs in Downloads. Then start it with
  `cd ~/job-search-assistant-main && python3 scanner/start.py`.
- **By email instead:** [docs/09-tool-setup.md](docs/09-tool-setup.md). It needs an address that can make an "app password", like Gmail, Yahoo or iCloud.
- **Ask an AI about a job:** choose *ask any AI about a job* and type its number. The ad, what you said about yourself and four questions (should I
  apply, what do I have and miss, what to find out first, a cover letter) are copied. Paste them in any AI chat. On Linux they land in a file.
- **More places to look:** it can read the job pages of 80,000 employers. Instead of a name you can also paste a careers link or an RSS feed. And it can read
  LinkedIn's own alert emails, if you want that ([docs/06-daily-scan.md](docs/06-daily-scan.md)).
- **Ready-made settings** for fourteen kinds of work, from nurse and electrician to finance, IT support, teaching and a first job: [examples/searches](examples/searches).
- **A new version?** It checks once a week and tells you. Download the ZIP again (on a Mac, put the old folder in the Trash first). Your answers and lists
  are in their own folder, so they stay.

</details>

<details>
<summary><a name="a-local-ai"></a><b>Using a local AI (Ollama, LM Studio, Jan)</b></summary>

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
skip steps. Other assistants that can run commands (Gemini CLI, Cursor and others) should work too.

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

Python 3.9+ and nothing else, with tests on Windows, Mac and Linux. [`docs/architecture.md`](docs/architecture.md) shows how to add a job site in one file.
Know a trade well? One line in [`occupations.py`](scanner/engine/occupations.py) helps everyone who does that work.
[`AGENTS.md`](AGENTS.md) is where an AI starts, and [`CHANGELOG.md`](CHANGELOG.md) says what changed. [MIT license](LICENSE).

</details>
