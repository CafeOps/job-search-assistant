"""The digest as a page for the browser: the same words, with links to click."""
from __future__ import annotations

import html
import re

LOOK = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>%s</title>
<style>
:root { color-scheme: light dark }
body { font: 17px/1.5 system-ui, sans-serif; max-width: 46rem; margin: 2rem auto; padding: 0 1rem }
h1 { font-size: 1.5rem } h2 { font-size: 1.15rem; margin: 1.8rem 0 .3rem } h3 { font-size: 1rem; margin: 2.4rem 0 .4rem }
p { margin: .2rem 0 } .flag { color: #b45309 } @media (prefers-color-scheme: dark) { .flag { color: #fbbf24 } }
</style></head><body>
%s
</body></html>
"""
_URL = re.compile(r"https?://[^\s<>\"']+")


def _link(url, words):
    return f'<a href="{html.escape(url)}" target="_blank" rel="noreferrer">{html.escape(words)}</a>'


def _line(line, link):
    """One line of the digest. link: the address of the pick that starts on this line."""
    e, url = html.escape, _URL.search(line)
    if re.match(r"\d+\. ", line):
        return f"<h2>{_link(link, line) if link else e(line)}</h2>"
    if line.startswith("Job scan "):
        return f"<h1>{e(line)}</h1>"
    if re.match(r"[A-Z][A-Z' ]{7,}", line):
        return f"<h3>{e(line)}</h3>"
    if line.startswith("- ") and url:
        return f"<p>&bull; {_link(url.group(), line[2:url.start()].rstrip(' :'))} {e(line[url.end():])}</p>"
    if url:
        return f"<p>{e(line[:url.start()])}{_link(url.group(), 'open the posting' if line.strip() == url.group() else url.group())}{e(line[url.end():])}</p>"
    named = re.match(r"([A-Z][A-Za-z ]{1,16}): (.+)", line)
    if named:
        return f'<p{" class=flag" if named.group(1) == "Flag" else ""}><b>{e(named.group(1))}:</b> {e(named.group(2))}</p>'
    return f"<p>{e(line)}</p>"


def page(digest):
    """The text of a digest -> HTML. Every word is escaped, because strangers wrote the postings."""
    lines, out = digest.splitlines(), []
    for i, line in enumerate(lines):
        if not line.strip() or line.startswith(("Link: ", "Batch: ")):
            continue
        rest = lines[i + 1:lines.index("", i) if "" in lines[i:] else None]
        out.append(_line(line, next((x[6:].strip() for x in rest if x.startswith("Link: http")), "")))
    return LOOK % (html.escape(next((x for x in lines if x.startswith("Job scan ")), "Jobs")), "\n".join(out))
