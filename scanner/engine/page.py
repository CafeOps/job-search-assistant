"""The digest as a page for the browser: the same words, with links to click."""
from __future__ import annotations

import html
import re

from .digest import _address

LOOK = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>%s</title>
<style>
:root { color-scheme: light dark; --ink: #1c2430; --soft: #5a6575; --line: #dce1e8; --card: #fff; --back: #f4f6f9; --link: #1d4fd7; --flag: #9a4b00 }
@media (prefers-color-scheme: dark) {
  :root { --ink: #e7ebf1; --soft: #9ba7b7; --line: #2c3747; --card: #161e2a; --back: #0d131c; --link: #8db5ff; --flag: #f8bd4b }
}
body { font: 16px/1.55 system-ui, sans-serif; max-width: 46rem; margin: 2.5rem auto; padding: 0 1rem; color: var(--ink); background: var(--back) }
h1 { font-size: 1.6rem; margin: 1.8rem 0 .2rem } h2 { font-size: 1.15rem; margin: 0 0 .4rem } h3 { font-size: .95rem; margin: 2.2rem 0 .4rem }
p { margin: .15rem 0 } b { color: var(--soft); font-weight: 500 }
a { color: var(--link) } h2 a { text-decoration: none } h2 a:hover { text-decoration: underline }
section { background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 1rem 1.2rem; margin: 1rem 0 }
.flag, .flag b { color: var(--flag) }
</style></head><body>
%s
</body></html>
"""
_URL = re.compile(r"https?://[^\s<>\"']+")
# A job in a list ends with its link, and maybe a note. An address inside its title is not that link.
_LISTED = re.compile(r"- (.*\)): (https?://\S+)(?=$|  \[)")


def _link(url, words):
    return f'<a href="{html.escape(url)}" target="_blank" rel="noreferrer">{html.escape(words)}</a>'


def _may_link(url):
    """The address at the end of a list line. One that closes more brackets than it opens has taken ours: a stranger wrote it."""
    return bool(_address({"link": url})) and url.count(")") <= url.count("(")


def _line(line, link):
    """One line of the digest. link: the address of the pick that starts on this line."""
    e, url, listed = html.escape, _URL.search(line), _LISTED.match(line)
    if re.match(r"\d+\. ", line):
        return f"<h2>{_link(link, line) if link else e(line)}</h2>"
    if line.startswith("Job scan "):
        return f"<h1>{e(line)}</h1>"
    if re.match(r"[A-Z][A-Z' ]{7,}(?=[(:]|$)", line):
        return f"<h3>{e(line)}</h3>"
    if listed and _may_link(listed.group(2)):
        return f"<p>&bull; {_link(listed.group(2), listed.group(1))} {e(line[listed.end():])}</p>"
    named = re.match(r"([A-Z][A-Za-z ]{1,16}): (.+)", line)
    if named:
        return f'<p{" class=flag" if named.group(1) == "Flag" else ""}><b>{e(named.group(1))}:</b> {e(named.group(2))}</p>'
    if url and not line.startswith("- "):
        words = "open the posting" if line.strip() == url.group() else url.group()
        return f"<p>{e(line[:url.start()])}{_link(url.group(), words)}{e(line[url.end():])}</p>"
    return f"<p>{e(line)}</p>"


def page(digest: str) -> str:
    """The text of a digest -> HTML. Every word is escaped, because strangers wrote the postings."""
    out = []
    for block in re.split(r"\n\s*\n", digest.strip()):
        lines = block.splitlines()
        link = next((x[6:].strip() for x in lines if x.startswith(("Link: http://", "Link: https://"))), "")
        body = "\n".join(_line(x, link) for x in lines if not x.startswith(("Link: ", "Batch: ")))
        out.append(f"<section>{body}</section>" if re.match(r"\d+\. ", block) else body)          # each pick is a card
    return LOOK % (html.escape(next((x for x in digest.splitlines() if x.startswith("Job scan ")), "Jobs")), "\n".join(out))
