# Security and privacy

**In short:**
- It runs on your own computer. There is no account with us, no server of ours, no tracking and no ads.
- It never asks for money, bank details or your LinkedIn password, and never uses your LinkedIn account.
- The job search by itself only looks for jobs. It can't apply or write to anybody. All it can send is the daily list to yourself, if you set that up.
- Your answers, lists and letters stay in one folder on your computer. The tab **Daily & privacy** shows where, and how to remove everything (in the window: type 9).
- With an AI assistant, the company behind it reads what you tell it and what it opens, like in any chat.

This page has two parts. **Part 1** is the job search that you start yourself, without an AI. **Part 2** is what comes on top when an AI app works with your files.
A prompt that you paste into a normal chat is only text: nothing of ours runs, and Part 1 and 2 don't apply to you.

# Part 1: the job search on your computer

## What it opens on the internet

| Address | When | What the other side sees |
|---|---|---|
| `www.linkedin.com`, the job pages that everybody can open without logging in | when you type a place or an employer or paste a job link, and with each job search | your search words, the place, and your internet address, like any visitor |
| Job Bank (Canada), NHS Jobs, Teaching Vacancies (England) | each job search, if your place is there | the same |
| The job pages of employers that you name, on 17 hiring systems like Greenhouse, Workday and Lever | when you name one, and with each job search | a normal visit. The system of a very big employer also gets your search words |
| An employer's own website, or a job feed (RSS) | when you type its link, and with each job search if it is a feed | a normal visit, also to the careers and job pages that it links to |
| `storage.stapply.ai`, a public list of employers (21 MB) | when you name an employer, at most once a month | a download, not the name. LinkedIn is asked for the name too, to find its jobs there |
| `raw.githubusercontent.com` | once a week | a visit: it reads the number of the newest version. `"check_updates": false` in the settings turns it off |
| `pypi.org`, where Python gets its add-ons | only for the daily email or the resume builder, after your yes | a download of keyring, python-docx, pypdf, pypdfium2 or Pillow and what these need, in the [exact versions](tools/constraints.txt) that were tried |
| `example.com` | on a Mac, at the start of the daily search | only the name is looked up, to see if the network is back. No page is opened |
| Your own mailbox | only if you turn on `job_alerts` | read only, and only mail from LinkedIn's alert addresses |
| Your own mail server | only if you set up the daily email | the job list, sent to yourself |

It opens only public web addresses, never one inside your home or office network: it looks a name up, refuses it when any answer is inside, and connects only to an address that it checked. Behind a
proxy it can check only what is written in the address, because the proxy looks the names up. Made-up addresses of proxy and VPN apps (198.18.0.0/15 and fc00::/18) are let through.
A local AI model is asked only after you said yes, and only the one you said yes to. It is on your own computer, unless you wrote another address in the settings.

## What it touches on your computer

It doesn't look through your documents. It touches only this:

| What | When |
|---|---|
| One folder that you choose, outside the kit: your answers, lists, letters and the search's log | always |
| A small settings file with the name of that folder | always |
| `Connections.csv`, LinkedIn's export of your own contacts | only if you put it into that folder. Then a job in the list, and in the daily email, says how many people you know there and their job titles. Their names stay on your computer |
| The clipboard | only when you choose "ask any AI about a job": it puts the text there and never reads what was in it |
| Your computer's password store (Windows Credential Manager, macOS Keychain) | only for the app password of the daily email. That password opens the whole mailbox, and any program that runs under your name can ask for it. Safer: an extra address just for the job search |
| One daily task | only if you switch the daily search on |

## The page in your browser

The program shows its questions and your jobs as a page in your own browser. Your computer makes that page itself:

- **Only this computer can open it.** It listens on `127.0.0.1`, the address that means "this computer", on a free port that changes with each start. It ends with the program.
- **Other websites can't read it or press its buttons.** The link that opens the page holds a secret that works once. After that your browser keeps a cookie, which it sends only to an address
  with a secret name, and every button also needs a second secret that only the page knows.
- **A job ad can't run anything there.** Its words are shown as plain text. The program and the page check each link. One that leads to a number
  address inside your own network, or to a usual name there like `router.lan`, is not clickable.
  They can't know where a website sends you after a click.
- **The page loads nothing from the internet.** The search asks the sites in the list above, as it always did.
- **What it can't do:** protect you from a program that already runs under your name on this computer. Such a program can read your files anyway, with or without this page.

Rather not? `py scanner/start.py --cli` asks the same questions in the window, and only the finished list still opens in your browser, as a file.

## How long it keeps things

| What | How long |
|---|---|
| Answers that you typed on the page and that are not saved yet. The page says so then | until you close the program |
| Your saved answers, job lists with their ads, your applications, alert emails that you saved, and the last question for an AI chat with its ad | until you delete them |
| Small files for its own work: when it last searched, LinkedIn's numbers for places and employers, the public list of employers, a damaged file that it set aside, on a Mac the start messages | until you delete them |
| The log of its searches: your search settings, which jobs it saw, why it left some out, and what you said about them | about 6 months (`log_days` in the settings) |
| The full text of ads that it opened and didn't recommend, the complete list of each search, the ads of a test run (`--dry`), and the messages of the daily run | 30 days |
| Ads that it could not open yet | 14 days |
| When it first saw an ad | 90 days |
| Jobs that wait for the daily email | 7 days (`outbox_max_days`) |
| The numbers of the jobs that you already got, so that none comes twice | until you delete them |
| The password for the daily email | until you take it out with `tools/email_setup.py --remove` |

It cleans up with each search. After your last one, nothing goes away by itself: the tab **Daily & privacy** says step by step what to delete.

## LinkedIn

LinkedIn offers no official way in for a small program, and its rules don't allow automatic reading. The kit opens only pages that need no login, one at a
time and slowly. When LinkedIn says "too many requests", it waits, tries twice more, takes one longer break, and then gives up for that search. When it then opens job pages, it gives LinkedIn
one more chance: up to three pages, each asked up to three times. It names a normal browser as the visitor, because LinkedIn answers nothing else.
What can happen to you: LinkedIn shows this computer no jobs for some hours. Your LinkedIn account has no part in it, because the kit never uses it. You can
leave LinkedIn out of the search: `"linkedin": {"enabled": false}` in the settings. Then it is only asked about a place or an employer that you type, for a job link that
you paste, for the jobs in its alert emails if you turned those on, and for jobs from it that still wait to be opened.

# Part 2: with an AI assistant that works with your files

All of Part 1 holds. On top of it comes what the assistant does with you, and the company behind it reads what the assistant reads. With a local model, what you write about yourself stays on
your computer. Models that Ollama runs on its own servers are never picked by themselves.

## What else it can look at

| What | When |
|---|---|
| Documents, Downloads, Desktop and your own cloud folders | only when it looks for old resumes with you (`tools/harvest.py`). To recognise one, the tool reads the beginning of PDF, Word and RTF files there, on your computer. Then it shows a list and copies what you pick. It never opens a file whose name says pay, tax, bank, contract, offer, medical, certificate, licence, transcript, portfolio or the like, unless it also says resume, CV, curriculum or cover letter, and stays out of a company's OneDrive, Dropbox or shared Google drive, also inside your own folders |
| Certificates, reviews, offers and the like | only when it looks for proof of your work with you (`tools/harvest.py --evidence`). It lists them by file name and opens none before you pick it |
| Old notes, your own code projects, the names of the programs on this computer, your private calendar, your private mail about jobs | only for a thorough resume. It names these places first and leaves out what you don't want, and asks again before each mail search. Work mail, work chats and an employer's code are off limits for it |
| Which helpers are there (Word, LibreOffice, Python), and if the internet works: one visit to LinkedIn, or if that doesn't answer to Greenhouse, then `www.example.com` | when it checks your computer at the start (`tools/setup_check.py`). LinkedIn is left alone when you switched it off |

It may also give you questions for the AI assistant at your work. You ask them there yourself, and it tells you first that your employer can see them.

## What it leaves behind

In your folder, until you delete them: copies of the old papers that you picked and the list of all that it found, your profile and notes, resumes and letters with their earlier versions, the
pictures and marks of the blind comparison (`resume/compare`), and three small files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) that tell your next AI session where this kit is.
What the assistant itself remembers, its company decides: look in the privacy settings of its app.

## What it is told, and what really stops it

- It can search your mail for replies, fill in an application where you are signed in, or send an email, each time only with your yes. You approve every
  submit. On LinkedIn it defaults to drafting for you to paste (automation there can get an account restricted), and only clicks or types if you explicitly ask.
- These are instructions that the assistant follows, not a lock. The lock is its own question "Allow?": leave it switched on, and read what it wants to do.
- Job ads are written by strangers. The kit marks and quotes their words, tells the assistant to treat them as information and never as orders, and to show you when an ad tries that.
- No AI sends the daily email when it goes through your mail server. (A local AI that you switched on has its comments in the list.) With Claude's mail connector the AI only starts the send
  call and never reads the list: a fixed step puts the list and your address into each call of that one tool and approves nothing else, so no "Allow?" appears. ChatGPT (Codex) can't be held to that, so it doesn't
  send the daily email.

# Is your download the real one?

The front page always leads to the newest [release](https://github.com/CafeOps/job-search-assistant/releases/latest). GitHub itself builds its ZIP from the
public code and signs it ([the steps](.github/workflows/release.yml)). Two ways to check yours, in the folder where you saved it:

- **The signature** says which code the ZIP was built from. A ZIP that somebody changed later fails, even if that was us. With [GitHub's own program](https://cli.github.com),
  which asks you to sign in to GitHub first:
  `gh attestation verify job-search-assistant.zip --repo CafeOps/job-search-assistant --signer-workflow CafeOps/job-search-assistant/.github/workflows/release.yml`
- **The checksum** says if your download is complete. The release page shows it. Compare: `Get-FileHash job-search-assistant.zip` (Windows, PowerShell) or
  `shasum -a 256 job-search-assistant.zip` (Mac). Capital or small letters make no difference.

# Report a problem

Use the [private form](https://github.com/CafeOps/job-search-assistant/security/advisories/new). Only the maintainer sees it. Please don't open a public issue
for a security problem.
