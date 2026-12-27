# Security and privacy

## What the kit does

- Runs on your own computer, from source you can read. No account with us, no server of ours, no tracking.
- Reads public job pages: LinkedIn, the job services and the employers you choose. LinkedIn sees your search words and the place.
- Reads your mailbox only if you turn on `job_alerts`: read only, only mail from LinkedIn's alert addresses, and only from a mail server whose
  certificate is right.
- Keeps your email app password in your computer's own password store (Windows Credential Manager, macOS Keychain).
- Keeps your files in a folder you choose, outside the kit. The scan's log stays there too.
- Asks GitHub once a week for the number of the newest version, nothing else. `"check_updates": false` in the settings turns that off.
- Downloads a public list of employers once a month, to look employers up on your computer. LinkedIn also sees the names you look for there.

## What the scan does not do

- It never logs in to LinkedIn, and never uses your account or cookies.
- When a site says "too many requests", it waits, and then stops.
- It sends nothing by itself, apart from the daily email to you, and only after you set that up. A question for an AI chat is only copied: you paste it.

## When you use an AI assistant

- When you ask, and with your yes each time, it can also search your mail for replies, fill in an application on a page where you are signed in, or
  send an email whose exact text you approved. You approve every submit. On LinkedIn it only drafts: you paste.
- The assistant's company processes what it reads, like any chat. With a local model (`local_ai`, `rate_jobs.py`), what you write about yourself stays
  on your computer. Models that Ollama runs on its own servers are never picked by themselves.
- Job postings are written by strangers. The kit tells the assistant to treat them as information and never as orders. The `claude` and `codex` email
  modes pass the list through an AI that can send mail, and with `codex` it can also open files. The `smtp` mode has no AI in it.

## Report a problem

Open an issue that only says "I found a security problem", without details, and you'll get a private way to send them.
