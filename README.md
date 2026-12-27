# Job Search Assistant

**Looking for work? This finds real jobs that fit you and puts them in one short list.**

For any kind of work, and free. You need a computer (Windows, Mac or Linux), not a phone.

Here is a real example. For a cook in Halifax it found 8 jobs. Three of them, with the employers' names changed:

> **1. Grill Cook - Harbour Catering**\
> Where: Halifax, Nova Scotia, Canada\
> Asks for: Must be able to acquire food safety certification
>
> **2. Cook, Part-Time, Permanent - Lakeside Retirement Living**\
> Pay: $19.67 to $22.72 an hour\
> Asks for: Minimum of 2 years of experience in a high-volume kitchen | A high-school diploma or a GED
>
> **3. Line cook - Corner Dessert Bar**\
> Pay: $39,520 a year (listed as $19.00 hourly)\
> Flag: Mentions: weekends.

There are two ways to use it. **Not sure? Take option 1.** Want help with your resume and applications too? Take option 2.

## Option 1: Just find me jobs

The easiest. It works with no AI, with a free AI chat (ChatGPT, Claude, Gemini), or with [an AI on your own computer](#a-local-ai).

1. **Install Python**, a free program this needs. At [python.org](https://www.python.org/downloads/), click the big yellow button. Then open the
   downloaded file and click **Install** (on a Mac, **Continue** a few times first). On Windows a black window may open after that: press Enter at each question.
2. **Download this.** Click the green **Code** button at the top of this page, then **Download ZIP**
   ([or just click here](https://github.com/CafeOps/job-search-assistant/archive/refs/heads/main.zip)).
   Then unzip it: right-click the file and choose **Extract All** (on a Mac, double-click it).
3. **Start it.**
   - **Windows:** open the new folder (and the one inside it), and double-click **start.bat** (it may just say **start**). If Windows warns you that it
     doesn't know this file, that's normal: click **More info**, then **Run anyway**.
   - **Mac:** press Command and Space, type **Terminal** and press Enter. Type `python3` and a space. Then open the new folder, open **scanner**, drag the
     file **start.py** into the Terminal window, and press Enter. (Linux: the same.)

It asks a few questions in that window: which jobs, where, the least pay you'd take. A few minutes later your jobs open in your browser, with links to click.
Do step 3 again any time for a small menu: look for new jobs, look every day by itself, or copy a job into any AI chat to ask if you should apply.

## Option 2: Have an AI handle everything

It finds jobs, rebuilds your resume, fills in applications and helps you practice for interviews. Nothing is sent without your OK.

1. Get the app on your computer (the website can't do this) and sign in: [ChatGPT](https://chatgpt.com/download/) or [Claude](https://claude.com/download).
2. On the left, click **Codex** (in ChatGPT) or **Code** (in Claude). Codex comes with every ChatGPT plan, but the free plan only gives you a little. Code
   needs a paid Claude plan.
3. Paste this, just as it is. If it asks for a folder, **Documents** is fine.

```text
Download https://github.com/CafeOps/job-search-assistant and set it up for me. Read AGENTS.md first.
Do the computer setup yourself. Ask me only for personal answers, sign-ins and approvals.
```

Next time, type "continue" in that chat, or in a new one in the same folder.

## Where it looks

- **LinkedIn**, in most countries, without logging in
- **Official job boards:** Job Bank (Canada), NHS Jobs and Teaching Vacancies (England)
- **Companies by name**, like "Cleveland Clinic" or "Home Depot", on their own job pages
- **Your town:** type "Houston" and pick from employers like Houston ISD and Houston Methodist

## Good to know

- It's free, and you can pass it on: just send the link to this page ([MIT license](LICENSE)). Option 2 runs on your own ChatGPT or Claude plan.
- With option 1 it needs no passwords, and your answers and job lists stay on your computer. [What it does and never does](SECURITY.md)
- It's made for job ads in English.
- It can only look while your computer is on.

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
- **By email instead:** [docs/09-tool-setup.md](docs/09-tool-setup.md). It needs an address that can make an "app password", like Gmail, Yahoo or iCloud.
- **Ask an AI about a job:** choose *ask any AI about a job* and type its number. The ad, what you said about yourself and four questions (should I
  apply, what do I have and miss, what to find out first, a cover letter) are copied. Paste them in any AI chat. On Linux they land in a file.
- **More places to look:** it can read the job pages of 80,000 employers. Instead of a name you can also paste a careers link or an RSS feed. And it can read
  LinkedIn's own alert emails, if you want that ([docs/06-daily-scan.md](docs/06-daily-scan.md)).
- **Ready-made settings** for fourteen kinds of work, from nurse and electrician to finance, IT support, teaching and a first job: [examples/searches](examples/searches).
- **A new version?** It checks once a week and tells you. Download the ZIP again. Your answers and lists are in their own folder, so they stay.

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
