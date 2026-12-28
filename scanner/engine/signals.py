"""Things a posting says that a word count misses: office days, years asked for, and words the user watches for.
They become notes on the pick, never rejections, because postings are loose with this wording."""
from __future__ import annotations

import re

_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_N = r"(?:\d|one|two|three|four|five)"
_PLACE = r"(?:in[- ](?:the )?office|on-?\s?site|in[- ]person|at (?:the|our) office|from (?:the|our) office|office)"
_DAYS = [
    re.compile(rf"\b({_N})(?:\s*(?:-|to)\s*{_N})?\+?\s*(?:\(\d\)\s*)?(?:required |mandatory |full )?(?:office |on-?site |in-office )?"
               rf"days?\s*(?:a|per|/|each|every)\s*week\s*(?:\w+\s+){{0,3}}?{_PLACE}", re.I),
    re.compile(rf"\b({_N})\+?\s*(?:required |mandatory )?(?:office|on-?site|in-office|in-person)\s+days?\b", re.I),
    re.compile(rf"\b{_PLACE}\s*(?:for |at least |a minimum of |minimum )*({_N})\+?\s*(?:\(\d\)\s*)?days?\b", re.I),
    re.compile(rf"\b({_N})\s*days?\s*{_PLACE}", re.I),
]
_ALL_WEEK = re.compile(r"\b(?:fully|100%|entirely)\s+(?:on-?\s?site|in[- ](?:the )?office|in[- ]person)|"
                       r"not (?:a )?remote (?:role|position|job)|no remote", re.I)
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_Y = r"(?:\d{1,2}|" + "|".join(_WORDS) + r")"
_YEARS = re.compile(rf"\b({_Y})\s*(?:\(\d+\)\s*)?(?:\+|plus)?\s*(?:(?:-|\u2013|to)\s*{_Y}\s*)?(?:\(\d+\)\s*)?(?:\+\s*)?(?:or more\s+)?years?['\u2019]?\s*"
                    rf"(?:of\s+)?(?:[\w/&,'-]+\s+){{0,6}}?experience|experience\s*(?:of\s*|:\s*)?(?:at least\s*)?({_Y})\s*\+?\s*years", re.I)
_PAPER = re.compile(r"\b(?:(?<!high )(?<!strong )(?<!great )degree(?! of (?!science|arts|education|nursing))|diploma|certificate|certification|licen[cs]ed?|registration(?! (?:fee|form|number))|registered with|nvq|"
                    r"red seal|journeyman|apprenticeship|ged|high school|bachelor|master'?s|driver'?s? licen[cs]e|driving licen[cs]e)\b", re.I)
_NEGATED = re.compile(r"\b(?:no|not|without|never|zero)\b[^.;:!?\n]*$", re.I)     # "No travel, on-call or weekend work"
_ENGLISH = re.compile(r"\b(?:the|and|you|your|with|for|our|will|are|to)\b", re.I)


def office_days(s):
    """Office days a week that the posting asks for, or None."""
    if _ALL_WEEK.search(s or ""):
        return 5
    found = [m.group(1).lower() for rx in _DAYS for m in rx.finditer(s or "")]
    return max((_NUM.get(x) or int(x) for x in found), default=None) if found else None


def years_asked(s):
    """The most years of experience the posting asks for, or None."""
    found = [_WORDS.get((a or b).lower()) or int(a or b) for a, b in _YEARS.findall(s or "")]
    return max((n for n in found if n <= 25), default=None)


def asks_for(desc, most=110):
    """What the posting itself wants: its first words about years of experience and about a licence, diploma or degree. -> list."""
    out = []
    for rx in (_YEARS, _PAPER):
        for m in rx.finditer(desc or ""):
            if rx is _YEARS and (years_asked(m.group(0)) or 99) > 25:
                continue                # "celebrating over 30 years of experience" is about the employer
            start = max(desc.rfind(x, 0, m.start()) for x in ("\n", ". ", "; ", "\u2022")) + 1
            end = min((i for i in (desc.find(x, m.end()) for x in ("\n", ". ", "; ", "\u2022")) if i > 0), default=len(desc))
            line = " ".join(desc[start:end].split()).strip(" -*.:")
            if len(line) > most:        # keep the part around the words that matter
                at = max(0, m.start() - start - 40)
                line = ("..." if at else "") + line[at:at + most].strip() + "..."
            if len(line) > 8 and not any(line[:40] in x or x[:40] in line for x in out):
                out.append(line)
                break
    return out


def concerns(j, s):
    """-> list of notes that go against what the user wants."""
    body = f"{j.get('title', '')}. {j.get('location', '')}. {j.get('desc', '')}"
    out = []
    days = office_days(body)
    if s.max_office_days is not None and days is not None and days > s.max_office_days:
        out.append(f"Asks for {days} office days a week. Your limit is {s.max_office_days}.")
    years = years_asked(body)
    if s.years_experience is not None and years is not None and years > s.years_experience:
        out.append(f"Asks for {years} years of experience. You have {s.years_experience:g}.")
    hits = [label for label, rx in s.watch_for if any(not _NEGATED.search(body[max(0, m.start() - 60):m.start()]) for m in rx.finditer(body))]
    if hits:
        out.append("Mentions: " + ", ".join(hits) + ".")
    return out


def in_english(text):
    """Any longer English ad is full of these words. A short text gets the benefit of the doubt."""
    words = re.findall(r"[^\W\d_]+", str(text or ""))
    return len(words) < 60 or len(_ENGLISH.findall(text)) > 0.05 * len(words)
