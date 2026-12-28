# How the scanner is built

For people who want to read or change the code. Users don't need this page.

Standard library only, Python 3.9 or newer. One rule per module: it has one reason to change.

```
scanner/
  start.py            plain questions and a small menu, for people without an AI. Writes the same settings
  jobscan.py          the command line. Reads arguments, calls the engine, prints
  linkedin_jobs.py    LinkedIn's public pages: a polite client, search, reading, and a tool mode for local AI apps.
                      Works alone. The engine uses it too, so there is one copy of the LinkedIn code
  rate_jobs.py        asks a local AI model which jobs fit. Works alone
  send_email.py       sends a digest by SMTP
  run.ps1, run.sh     what the schedule starts: scan, email, confirm
  engine/
    scan.py           one scan from start to finish. The only module that knows the order of the steps
    settings.py       scanner-config.json -> ready-to-use rules, and the check for mistakes
    sources/          where jobs come from. One file per site
    jobs.py           the job record, its dates, and "is this the same job?"
    rules.py          the user's filters. Takes a job and the settings, returns a reason or None
    pay.py  contracts.py  places.py  signals.py      what a posting says about each of these
    occupations.py    other names for common jobs ("registered nurse" is also RN). Add your own trade here
    network.py        who the user knows at an employer
    opinion.py        asks the user's local AI about each pick
    digest.py         the email's text. page.py turns it into a page with links
    newer.py          is there a newer version of the kit?
    store.py          everything remembered between runs
    runlog.py         the log
    insights.py       what the log means: the report, the weekly advice, trying a setting
    mailbox.py        reads job alert emails
    find_employer.py  from an employer's name or careers link to a watchlist entry
    report.py         problems and counts of one run
```

Who may use whom: `jobscan.py` -> `scan.py` -> everything else. The modules that read postings (`pay`, `contracts`, `places`,
`signals`, `jobs`) know nothing about settings files, the network or the disk, so they are easy to test and reuse.

## A job

A plain dict, because it is saved as JSON. `jobs.make_job()` is the only place that creates one. Later steps add to it: `flags`,
`stack_hits`, `pay`, `concerns`, `asks`, `near_miss`, and `reject` (the reason, or None).

## Add a job site

One new file in `engine/sources/`. Nothing else changes: the folder is read at the start, and the settings check, the
watchlist and `--find-employer` pick the new site up by themselves.

```python
from ..jobs import make_job
from .base import Board, collect, fetch_json


class Example(Board):
    name, label = "example", "Example"                       # "ats" in the watchlist, and the name in messages
    links = (r"jobs\.example\.com/(?P<slug>[\w-]+)",)        # how to recognise a careers link

    def find_at(self, entry, ctx):
        slug = entry["slug"]
        data = fetch_json(ctx, f"https://api.example.com/{slug}/jobs")
        return collect(ctx, entry.get("company") or slug, data["jobs"], lambda p: make_job(
            self.name, slug, p["id"], p["title"], entry.get("company") or slug, p["place"], p["posted"], p["url"], p["text"]))
```

`fetch_json` turns every failure into a message for the user. `collect` drops a broken record and counts it, so one never costs
the rest. A feed that lists the newest jobs first can use `newest_first` (see `workday.py`), an RSS feed `fetch_xml`. An official service that searches by
word and place goes in `official.py`. If the list has no full text, set `needs_reading = True` and write `read()` (see `smartrecruiters.py`). Add a test with
a small made-up answer to `scanner/tests/test_sources.py`.

## Promises the code keeps

- **A failed email loses nothing.** Picks wait in `outbox.json` until the mail step confirms their batch.
- **A refused site loses nothing.** Each source and each employer is read from its own last good day, what came before a failure is kept, and postings that
  were found but not opened wait in `unread.json`.
- **Unknown is not no.** A posting that can't be opened, a place that isn't clear, a missing pay: shown with a note, never rejected.
- **One bad posting, site or setting never stops a scan.** It is reported in the digest.
- **A dry run queues and sends nothing.** It writes a preview, and keeps the postings it opened for `--try`.
- **Polite to sites.** One request at a time, a gap between requests, longer waits when refused, then silence.
- **Nothing personal in a bug report.** Problems have fixed codes, and only the codes go in.
- **Old memory still works.** State files from version 1 are read as they are.

## Tests

`python -m unittest discover -s scanner/tests` and `-s tools/tests`. They use no network: `helpers.py` has a pretend internet and a
clock that never waits. `test_example.py` runs the example profile through the real scanner. If the digest's look changes, run it
with `--write` and read the new sample.

`tests.yml` runs them on Windows and Linux with every change. `tests-mac.yml` runs by itself every night on one of GitHub's Intel Macs, with the
real launchd. Started by hand it can also ask for Apple silicon, but GitHub often has no such machine, and then the run ends red after 15 minutes without a test.
After 60 days without a change GitHub switches the nightly run off: Actions, "tests on macOS", Enable workflow.
`release.yml` turns a pushed tag into a signed release ([`CONTRIBUTING.md`](../CONTRIBUTING.md)).

For a bug: write the failing test first, then the fix. After adding a file: `git ls-files > tools/kit_files.txt`.
