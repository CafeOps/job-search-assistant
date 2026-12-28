# Security and privacy

**In short:**
- It runs on your own computer. There is no account with us, no server of ours, no tracking and no ads.
- It never asks for money, bank details or your LinkedIn password, and never uses your LinkedIn account.
- Option 1 only looks for jobs. It can't apply or write to anybody. All it can send is the daily list to yourself, if you set that up.
- Your answers, lists and letters stay in one folder on your computer. Type 9 in the menu to see where, and how to remove everything.
- With an AI assistant, the company behind it reads what you tell it and what it opens, like in any chat.

The rest of this page is the list in detail: first what the program does by itself, for anyone who wants to check it against the code. Then what an AI assistant does more.

## What it opens on the internet

| Address | When | What the other side sees |
|---|---|---|
| `www.linkedin.com`, the job pages that everybody can open without logging in | when you type a place or an employer or paste a job link in the start window, and with each job search | your search words, the place, and your internet address, like any visitor |
| Job Bank (Canada), NHS Jobs, Teaching Vacancies (England) | each job search, if your place is there | the same |
| The job pages of employers that you name, on 17 hiring systems like Greenhouse, Workday and Lever | when you name one, and with each job search | a normal visit. The system of a very big employer also gets your search words |
| An employer's own website, or a job feed (RSS) | when you type its link, and with each job search if it is a feed | a normal visit, also to the careers and job pages that it links to |
| `storage.stapply.ai`, a public list of employers (21 MB) | when you name an employer, at most once a month | a download, not the name. LinkedIn is asked for the name too, to find its jobs there |
| `raw.githubusercontent.com` | once a week | a visit: it reads the number of the newest version. `"check_updates": false` in the settings turns it off |
| `pypi.org`, where Python gets its add-ons | only for the resume builder or the daily email, after your yes | a download of python-docx, pypdf, pypdfium2, Pillow or keyring and what these need, in the [exact versions](tools/constraints.txt) that were tried |
| LinkedIn. If it doesn't answer, Greenhouse, then `example.com` | when the setup checks your computer, also each time an AI assistant starts to work with the kit | one visit, to see if the internet works |
| Your own mailbox | only if you turn on `job_alerts` | read only, and only mail from LinkedIn's alert addresses |
| Your own mail server | only if you set up the daily email | the job list, sent to yourself |

A local AI model is asked only after you said yes, and only the one you said yes to. It is on your own computer, unless you wrote another address in the settings.

## What it reads and writes on your computer

| What | When |
|---|---|
| One folder that you choose, outside the kit: your answers, lists, letters, resumes and the scan's log | always |
| A small settings file with the name of that folder | always |
| Documents, Downloads, Desktop and your own cloud folders | only when an AI looks for old resumes with you (`tools/harvest.py`). To recognise an old resume it reads the beginning of PDF, Word and RTF files there, on your computer. Then it shows a list and copies what you pick. It never opens a file whose name says pay, tax, bank, contract, medical or the like, unless it also says resume, CV, curriculum or cover letter, and stays out of a company's OneDrive, Dropbox or shared Google drive |
| Certificates, reviews, offers and the like | only when an AI looks for proof of your work with you (`tools/harvest.py --evidence`). It lists them by file name and opens none before you pick it |
| Which helpers are there: Word, LibreOffice, a local AI like Ollama | when the setup checks your computer, or you start the search |
| The clipboard | only when you choose "ask any AI about a job": it puts the text there and never reads what was in it |
| Your computer's password store (Windows Credential Manager, macOS Keychain) | only for the app password of the daily email. That password opens the whole mailbox, and any program that runs under your name can ask for it. Safer: an extra address just for the job search |
| One daily task | only if you switch the daily search on |

## How long it keeps things

| What | How long |
|---|---|
| Your answers, job lists with their ads, letters, resumes, copies of old papers that you picked, the list of the old papers that it found, alert emails that you saved, and the last question for an AI chat with its ad | until you delete them |
| Small files for its own work: when it last searched, LinkedIn's numbers for places and employers, the public list of employers, a damaged file that it set aside, on a Mac the start messages | until you delete them |
| The log of its searches: your search settings, which jobs it saw, why it left some out, and what you said about them | about 6 months (`log_days` in the settings) |
| The full text of ads that it opened and didn't recommend, the complete list of each search, and the messages of the daily run | 30 days |
| Ads that it could not open yet | 14 days |
| When it first saw an ad | 90 days |
| Jobs that wait for the daily email | 7 days (`outbox_max_days`) |
| The numbers of the jobs that you already got, so that none comes twice | until you delete them |
| The password for the daily email | until you take it out with `tools/email_setup.py --remove` |
| What an AI assistant read | its company decides. Look in the privacy settings of its app |

It cleans up with each search. After your last one, nothing goes away by itself: type 9 in the menu, and it says step by step what to delete.

## LinkedIn

LinkedIn offers no official way in for a small program, and its rules don't allow automatic reading. The kit opens only pages that need no login, one at a
time and slowly. When LinkedIn says "too many requests", it waits, tries twice more, takes one longer break, and then gives up for that search. When it then opens job pages, it gives LinkedIn one more chance: up to three pages, each asked up to three times. It names a
normal browser as the visitor, because LinkedIn answers nothing else.
What can happen to you: LinkedIn shows this computer no jobs for some hours. Your LinkedIn account has no part in it, because the kit never uses it. You can
leave LinkedIn out of the search: `"linkedin": {"enabled": false}` in the settings. Then it is only asked about a place or an employer that you type, for a job link that
you paste, for the jobs in its alert emails if you turned those on, for jobs from it that still wait to be opened, and to see if the internet works.

## When you use an AI assistant

- The company behind it reads what you tell it and what it opens, like in any chat. With a local model, what you write about yourself stays on your computer.
  Models that Ollama runs on its own servers are never picked by themselves.
- For a thorough resume it can look in more places: old notes, your own code projects, the names of the programs on this computer, your private calendar, and
  your private mail about jobs, with a yes for each search. It names these places first and leaves out what you don't want. Work mail, work chats and an
  employer's code are off limits for it.
- It may also give you questions for the AI assistant at your work. You ask them there yourself, and it tells you first that your employer can see them.
- It can search your mail for replies, fill in an application where you are signed in, or send an email, each time only with your yes. You approve every
  submit. On LinkedIn it only drafts: you paste.
- These are instructions that the assistant follows, not a lock. The lock is its own question "Allow?": leave it switched on, and read what it wants to do.
- Job ads are written by strangers. The kit tells the assistant to treat them as information and never as orders, and to show you when an ad tries that.
- No AI sends the daily email when it goes through your mail server. (A local AI that you switched on has its comments in the list.) With Claude's mail connector the AI only starts the send call and never reads the
  list: a fixed step puts the list and your address in, and approves only this one call, so no "Allow?" appears. ChatGPT (Codex) can't be held to that, so it doesn't send the daily email.

## Is your download the real one?

The front page always leads to the newest [release](https://github.com/CafeOps/job-search-assistant/releases/latest). From 2.2.2 on, GitHub itself builds its ZIP from the
public code and signs it ([the steps](.github/workflows/release.yml)). Two ways to check yours, in the folder where you saved it:

- **The signature** says which code the ZIP was built from. A ZIP that somebody changed later fails, even if that was us. With [GitHub's own program](https://cli.github.com),
  which asks you to sign in to GitHub first:
  `gh attestation verify job-search-assistant.zip --repo CafeOps/job-search-assistant`
- **The checksum** says if your download is complete. The release page shows it. Compare: `Get-FileHash job-search-assistant.zip` (Windows, PowerShell) or
  `shasum -a 256 job-search-assistant.zip` (Mac).

## Report a problem

Use the [private form](https://github.com/CafeOps/job-search-assistant/security/advisories/new). Only the maintainer sees it. Please don't open a public issue
for a security problem.
