# Help out

You don't need to be a programmer. Telling us what went wrong, or what your job is really called in the ads, helps as much as code.

**Everything here is public.** Leave out names, email addresses, resumes, settings and job lists.

## Something broke

In the folder you unzipped, run `python scanner/jobscan.py --bug-report` (Windows: `py` instead of `python`, Mac: `python3`). It prints a report with
nothing personal in it. Paste it into the [bug form](https://github.com/CafeOps/job-search-assistant/issues/new?template=bug-report.yml) and say what you expected.

## Add your trade

Employers have many names for the same job. One line in [`scanner/engine/occupations.py`](scanner/engine/occupations.py) teaches the search yours. It goes
into the plain list at the top of the file: what people type, then what the ads say.

```
electrician: electrical technician
```

A ready-made search for your work also helps: copy the closest file in [`examples/searches`](examples/searches) and change it. No code at all? Use the
[trade or site form](https://github.com/CafeOps/job-search-assistant/issues/new?template=trade-or-site.yml).

## Add a job site

One new file in `scanner/engine/sources/`, mostly 20 to 30 lines. [`docs/architecture.md`](docs/architecture.md) has a complete one to copy. Only public pages
and official feeds: no logins, one request at a time, and stop when the site says stop.

## Before you send a change

- The job search uses Python 3.9 and its standard library only. Nobody should have to install more for it.
- Run `python -m unittest discover -s scanner/tests` and `python -m unittest discover -s tools/tests`. They need no internet.
  GitHub tests every change on Windows and Linux, and a Mac tests what is in at night and before each release. Changed something for the Mac? Start "tests on macOS" for your
  branch by hand (Actions, Run workflow).
- `ruff check .` ([ruff](https://docs.astral.sh/ruff/), rules in `pyproject.toml`) finds names that don't exist and lines that nobody can read. GitHub runs it too.
- For a bug, first the test that fails, then the fix. For a new file, `git add` it, then `git ls-files > tools/kit_files.txt`.
- Made-up people and employers only, in tests and examples too.
- Short, plain words. The people who read this are looking for work, not for reading.

## Make a release

Everybody downloads the newest release and never `main`, so a fix reaches people only with a release.

1. Raise the number in `VERSION` and in the README's links to single files (a test compares them), and say in `CHANGELOG.md` what changed. Now and then also raise
   the versions in `tools/constraints.txt` and in `.github/workflows`: they are exact on purpose, so nothing newer comes in by itself.
2. Push it to a branch like `release-1.2.3`. That is the rehearsal: GitHub tests it and builds the ZIP, and neither signs nor publishes.
3. All green? Push the tag, without a message, because a message carries your name: `git tag v1.2.3` and `git push origin v1.2.3`. GitHub does the same again, signs
   the ZIP and leaves a draft under Releases. Read the draft and publish it.
4. Only then move `main` to the same commit: from that moment every copy tells its user about the new version.
