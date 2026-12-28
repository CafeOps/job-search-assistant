# 09. What your tool can do, and the fallbacks

Tested with three families, each on a paid plan:
- **ChatGPT:** Codex (app or terminal), or the ChatGPT desktop app.
- **Claude:** Claude Code (the Code tab in the desktop app, or a terminal), or the Claude desktop app.
- **Google Antigravity:** the app, or `agy` in a terminal.

In Antigravity, open the kit and the job-hunt folder together in a workspace of their own. Look at page images with `read_file`, and start the blind critic
with `invoke_subagent`. Ask the user to approve running outside its Terminal Sandbox for live job scans, the PDF from Word and the daily schedule.

Any other assistant that can read files and run commands on the user's computer should manage the same workflow, like Cursor, or Gemini CLI (it finds
AGENTS.md through `GEMINI.md`, and needs a paid API key or a company license since June 2026). These are not tested, so go one step at a time. Decide from
abilities, not the app's name.

## Abilities and fallbacks

`tools/setup_check.py` probes most of these and writes `<data>/SETUP.md`. Ask the user whether Gmail is
connected in their app. Browser control needs the readiness test below.

| Ability | Unlocks | Without it |
|---|---|---|
| Local files and terminal | profile files, harvest, scripts | the user runs your commands and pastes the output |
| Runs on the user's own computer (a cloud sandbox can't reach their folders or scheduler) | harvest, scheduling, password store | the user runs that command on their computer |
| Network | the job scan | the user runs the scan on their computer |
| Scheduler | the daily run | the user runs the scan when they want it |
| Password store plus a window or terminal | daily email by app password, reading job alert emails | mail connector, or digest-only |
| Mail connector (Gmail connected in ChatGPT or Claude settings) | "check my replies", and with Claude the daily email without a stored password | app password, or digest-only |
| Browser control | filling in applications | application packet the user fills in |

## The daily email: pick one

1. **App password (SMTP). Recommended:** plain Python sends the file, no AI reads it, and the same password lets the scan read
   LinkedIn's job alert emails (`docs/06-daily-scan.md`). `tools/email_setup.py --install-deps` (ask first), then
   `--configure --provider gmail --from <sender> --to <recipient>`. The user makes an app password (Gmail: turn
   on 2-Step Verification, then https://myaccount.google.com/apppasswords. Work, school and security-key-only
   accounts often can't, and Outlook.com accounts are often refused), runs `--password` themselves and pastes it into the box
   that opens. The password never goes through the chat. Say this before they make one: it opens the whole mailbox, to read and to
   send, and any program that runs under their name on this computer can ask the password store for it, also an AI that may run
   commands. An extra address just for the job search keeps that apart. Never read the password out of the store yourself. Then an approved `--test`. `--configure` writes the new
   settings aside: `--password` and `--test` use them, and the daily email goes on as before (a first setup: no email)
   until the user says the test arrived. Then run `--turn-on`.
2. **Claude's mail connector** (nothing to set up beyond connecting Gmail in the Claude app): `scanner/run.ps1 -Mail claude`
   or `MAIL=claude bash scanner/run.sh`. It runs `claude -p`, so it needs a current Claude Code (`claude update`). Check
   the Gmail tool's name with `/mcp` in Claude Code and set `email.claude_tool` if it differs. The tool has to take `to`,
   `subject` and `body`. A mail server of your own has to be added with `claude mcp add --scope user`: without that,
   it belongs to one folder and the daily run doesn't find it.

   Job ads are written by strangers, so the AI never reads the list. It starts without tools for files or commands and
   only makes the send call. A hook (a fixed step that Claude Code runs before the call) puts the address from the
   settings, the subject and the list into it. The kit approves no other tool call. It uses the default model unless
   `email.ai_model` is set. Picks count as sent only when the command exits cleanly and the last line it prints is exactly `SENT`.

   Prove it once before you rely on it. Gmail working in the chat doesn't prove the command-line run has it.
   First, in a fresh PowerShell or Terminal, check that the command exists (`Get-Command claude`, Mac
   `which claude`): the scheduled task can only run what is on the PATH. Then do one approved real run
   (`scanner\run.ps1 -Mail claude`) and look at the email. It fails safe: without `SENT` as the last line it stops with a
   failure that `--status` and the next digest show, and the picks stay queued. If it fails, use the app password.

   **ChatGPT (Codex) can't send the daily email.** `codex exec` can't be held to sending only this list, so words in
   a job ad could make it read files or write to somebody else. `-Mail codex` stops and says so, and the picks stay
   queued. Use the app password. A daily schedule that was set up with `-Mail codex` has to be set up again without it.
3. **Digest-only.** No email. The scan writes the digest file and the picks stay queued until the user has read
   it (`docs/06-daily-scan.md`).

## Filling in applications in the browser

- **Claude:** Claude in Chrome (the user's own Chrome), or the desktop app's built-in browser.
- **ChatGPT:** ChatGPT agent mode (its own browser), or computer use where the plan offers it.

In both, the user signs in to job sites and approves each submit. The AI never types a password. Some sites
block automated browsers. Run the readiness test in `docs/07-apply-on-behalf.md` first. If it fails, use the
application packet: every answer ready to paste, in the form's order.

## Optional extras

- **Drafts and outreach notes:** always fine. The user sends each one, or approves its exact text before you
  send it through a connector (`docs/08-outreach.md`).
- **Phone:** Claude Remote Control or the mobile apps. ChatGPT: the mobile app.

## When the search ends

Ask whether they want to pause (keep everything for next time) or remove it all. One yes per step.
- Stop the daily scan and remove the saved email password: the commands are in `docs/06-daily-scan.md`.
  With the mail connector, show them where to disconnect it in their AI app's settings.
- Update `scan:` and `email:` in PROGRESS.md and note it in AUTHORIZATIONS.md.
- The data folder: offer a backup copy to a drive of their own (say so if it syncs to a cloud service).
  STORIES, PROFILE, NUMBERS and SKILLS are worth keeping for the next search. Never delete the data folder
  yourself: tell them its path so they can.

## Acceptance checklist (run in both families before sharing a new version)

- [ ] **Startup:** a fresh session reads AGENTS.md (Codex and Antigravity directly, Claude through CLAUDE.md, ChatGPT desktop
      from the attached file) and starts at stage 0.
- [ ] **Recovery:** stop mid-intake, start a new session, say "continue". It resumes from PROGRESS.md without
      re-asking.
- [ ] **Resume:** from the example profile, `tools/build_resume.py` shows no FAIL, the AI looks at every page
      image, and the bullets map to STORIES and NUMBERS and pass the banned list.
- [ ] **Screening:** a pasted posting gets the verdict format from `docs/05-jd-screen.md`.
- [ ] **Daily email:** Claude's connector sends the digest and acknowledges the batch. SMTP and digest-only also work.
- [ ] **Applying:** the readiness test passes, or an application packet is produced.
- [ ] **No secrets in chat:** no password is ever asked for in the conversation.
