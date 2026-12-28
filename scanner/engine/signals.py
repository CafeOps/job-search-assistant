"""Things a posting says that a word count misses: office days, years asked for, words the user watches for, and an ad that wants the
user's money or papers before there is a job.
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
_YEARS = re.compile(rf"\b({_Y})\s*(?:\(\d+\)\s*)?(?:\+|plus)?\s*(?:(?:-|\u2013|to)\s*{_Y}\s*)?"
                    r"(?:\(\d+\)\s*)?(?:\+\s*)?(?:or more\s+)?years?['\u2019]?\s*"
                    rf"(?:of\s+)?(?:[\w/&,'-]+\s+){{0,6}}?experience|experience\s*(?:of\s*|:\s*)?(?:at least\s*)?({_Y})\s*\+?\s*years", re.I)
_PAPER = re.compile(r"\b(?:(?<!high )(?<!strong )(?<!great )degree(?! of (?!science|arts|education|nursing))|"
                    r"diploma|certificate|certification|licen[cs]ed?|registration(?! (?:fee|form|number))|registered with|nvq|"
                    r"red seal|journeyman|apprenticeship|ged|high school|bachelor|master'?s|driver'?s? licen[cs]e|driving licen[cs]e)\b", re.I)
_NEGATED = re.compile(r"\b(?:no|not|without|never|zero)\b[^.;:!?\n]*$", re.I)     # "No travel, on-call or weekend work"
_ENGLISH = re.compile(r"\b(?:the|and|you|your|with|for|our|will|are|to)\b", re.I)

# ---------- an ad that wants something from the user first ----------
# What some ads let the worker pay for. pay.py uses these words too: such an amount is not the pay.
_CHECK = (r"(?:(?:DBS|CRB|PVG|AccessNI|vetting)\b(?: (?:checks?|disclosure|certificate))?|"
          r"(?:background|police|criminal(?: records?)?|credit|security|medical|drug) (?:checks?|clearance|screening|tests?))")
_KIT = (r"(?:uniforms?|work ?wear|PPE|safety (?:boots|shoes)|(?:starter|welcome|starting|training) (?:kit|pack)|training (?:course|materials?)|"
        r"equipment(?! (?:operat|engineer|technic|handl|install|manag|hire|sales|rental))|ID (?:card|badge)|work permit|visa)")
COST = rf"(?:{_CHECK}|{_KIT})"
_FEE_FOR = (r"(?:registration|application|admin(?:istration)?|joining|sign-?up|enroll?ment|onboarding|processing|training|induction|"
            rf"booking|holding|{COST})")
FEE = (rf"(?:{_FEE_FOR} (?:fees?|costs?|charges?|deposit)|(?:fee|charge) for (?:your|the|an?) {COST}|"
       r"(?<!direct )deposit)\b")
YOU_PAY = (r"\b(?:you|candidates?|applicants?|(?:new )?starters?|workers|employees)(?:['\u2019]ll| will| must| would| should| shall| may| have to|"
           r" need to| (?:are|be) (?:asked|required|expected) to| to| also| only| just| first| then)* (?:pay|be charged)\b")
_SUM = r"(?:(?:[\u00a3\u20ac$]|GBP|EUR|USD) ?\d[\d,.]*|\d[\d,.]* ?(?:\u20ac|pounds?|euros?|dollars?|GBP|EUR|USD)\b)"
_SMALL_WORDS = (r"(?:us|for|towards|an?|the|your|their|own|any|one-off|once|small|(?:non-)?refundable|returnable|initial|upfront|enhanced|basic|"
                r"full|just|only|about|around|up to|of)")
_UNTIL = rf"(?: (?:{_SMALL_WORDS}|{_SUM}))* "
ANY_FEE = r"(?:fees?|charges?|costs?|deposits?)\b"
_NO_WAGE = r"(?![\d,.]* ?(?:an?|per|/) ?(?:hour|hr|year|annum)\b)"       # "Starters pay \u00a312.50 an hour" is a wage
# What people pay for at work, and not to get the work: "Staff pay \u00a32 for lunch", "Employees pay $40 a month for health insurance".
_NOT_AT_WORK = (r"(?!.{0,40}\b(?:parking|lunch|meals?|food|drinks?|canteen|gym|accommodation|rent|housing|lodging|transport|travel|bus|shuttle|"
                r"child ?care|nursery|pension|membership|insurance|coverage|health|benefits?|premiums?|social|products?|discount)\b)")
_PLEASE = r"(?:^|, |\b(?:please|then|first|simply|just) )"
_BY_YOU = r"by (?:you|the (?:candidate|applicant|worker|employee))\b"
# "you pay \u00a335 for your DBS check", "Pay \u00a320 for your uniform", "To apply, send \u00a325"
_ASKS_MONEY = [re.compile(rx, re.I) for rx in (
    rf"{YOU_PAY}{_UNTIL}(?:{COST}|{FEE}|training\b|registration\b|up ?front\b|to (?:register|secure)\b)",
    rf"{_PLEASE}pay{_UNTIL}(?:{COST}|{FEE}|to (?:register|secure)\b)",
    rf"{YOU_PAY}(?: {_SMALL_WORDS})* (?:(?:application|admin|processing) )?(?:{ANY_FEE}|{_SUM}{_NO_WAGE}){_NOT_AT_WORK}",
    rf"\b{ANY_FEE} (?:of|is) {_SUM} (?:to|for) (?:apply|applying|register|registering|join|joining|secure|your application)\b",
    rf"(?:{_PLEASE}|\b(?:must|to) )(?:send|transfer)(?: us)? {_SUM}")]
_ON_THE_WORKER = re.compile("|".join((
    rf"\b(?:paid|payable) {_BY_YOU}",
    r"\b(?:buy|purchase)(?: \w+){0,3} (?:gift cards?|(?:starter|training|welcome) (?:kit|pack))\b",
    rf"\b(?:{COST}|{FEE})(?:(?!\b(?:provided|supplied|included|free|we|our)\b).){{0,40}}?(?:\byou pay\b|\bat your own (?:cost|expense)|"
    rf"\b(?:covered|funded|bought|purchased) {_BY_YOU}|\b(?:deducted|taken) (?:from|out of) your\b)")), re.I)
_A_FEE = re.compile(rf"\b{FEE}", re.I)
_IS_DUE = re.compile(rf"{_SUM}|\b(?:small|one-off|(?:non-)?refundable|required|payable|needed|appl(?:y|ies)|up ?front|must be paid|"
                     r"before you start)\b", re.I)
# The employer pays, or the fee is somebody else's: "collect the deposit from guests", "NMC registration fee".
_NOT_YOURS = re.compile("|".join((
    r"\b(?:we|company|employer|trust|school|agency)(?:['\u2019]ll| will| also| can| always| gladly| fully)*"
    r" (?:pays?|covers?|funds?|meets?|refunds?|reimburse)\b",
    r"\breimburs|\bpaid (?:for )?by (?:us|the (?:company|employer|trust|school)|our)\b|\bfree of charge\b",
    r"\b(?:fees?|costs?|charges?|deposit)(?: (?:is|are|will be))?(?: fully)? (?:paid|covered|waived|included|free|funded)\b"
    r"(?! (?:by (?:you|the)|before|up ?front|in advance))",
    r"\b(?:NMC|HCPC|GMC|SIA|professional|annual)\b",
    r"\b(?:collect|tak(?:e|es|ing)\b|process(?!ing fee)|handl|receiv|record|refunds?\b|reconcil|invoic|manag|rental|propert)",
    r"\b(?:customer|shopper|guest|tenant|client|parent|patient|student|pupil|member|buyer)")), re.I)
_NONE_OF_IT = re.compile(r"^.{0,25}?\b(?:not (?!refundable)|none|nil|zero|never)\b", re.I)

_BANK = r"(?:bank (?:account )?(?:details?|info(?:rmation)?|numbers?|login)|(?:credit|debit) card (?:details?|numbers?))\b"
_PASS = r"\b(?:passport|national ID|identity (?:card|document)|ID (?:card|document)|photo ID|social security (?:card|number)|SSN)\b"
_COPY = r"\b(?:cop(?:y|ies)|photos?|pictures?|scans?|images?)\b"
_SEND = r"\b(?:send|e-?mail|text|whats ?app|message|upload|attach|submit|share|forward|include)\b"
_GIVE = rf"(?:{_SEND}|\b(?:provide|give|need|require|want|ask(?:ed)? for|enter|confirm|tell)\b)"
_TO_APPLY = r"(?=.*\b(?:to apply|with your application|before (?:the |your |an? )?interview|to register))"
_ASKS_PAPERS = [re.compile(rx, re.I) for rx in (
    rf"{_GIVE}.{{0,60}}?\byour\b.{{0,40}}?\b{_BANK}",
    rf"\byour\b.{{0,40}}?\b{_BANK}.{{0,40}}?{_SEND} (?:them|these)\b",
    rf"{_SEND}(?=.*(?:\bapply|application|\bCV\b|\bresume\b|{_PASS})).{{0,40}}?\b{_BANK}",
    rf"{_SEND}.{{0,70}}?(?:{_COPY}.{{0,30}}?{_PASS}|\byour .{{0,20}}?{_PASS}|{_PASS} (?:copy|photo|scan))",
    rf"{_GIVE}{_TO_APPLY}.{{0,70}}?{_COPY}.{{0,30}}?{_PASS}")]
_HAS_THE_JOB = re.compile(
    r"\b(?:once|after|when|upon|following|if)\b.{0,40}\b(?:offer(?:ed)?|hired|successful|appointed|employed)\b|\bfirst day\b|\bpayroll\b|"
    r"\b(?:once|after|when) you(?:['\u2019]ve| have)? (?:start|join)|\bsuccessful (?:candidate|applicant)|\bnew (?:hire|starter)", re.I)
_WARNS_YOU = re.compile(r"\bif (?:any|some)(?:one|body)|\bif you(?:['\u2019]re| are) (?:ever )?asked|"
                        r"\b(?:scam|fraud|beware|suspicious|legitimate)", re.I)
_WORD = r"[\w'\u2019\u00a3\u20ac$.%-]+"
# "No registration fee" and "we never ask you to pay for training", but not "No experience needed and you pay for training".
_NO_SUCH = re.compile(rf"\bno(?: (?!(?:and|but|you|just|only|experience)\b){_WORD}){{0,3}} $|"
                      rf"\b(?:not|never|without|\w+n['\u2019]t)(?: (?!(?:and|but|just|only)\b){_WORD}){{0,7}} $", re.I)

MONEY_FIRST = "This ad asks you for money. Don't pay to get a job. Ask first what it is for."
PAPERS_FIRST = ("This ad asks for your bank details or a copy of your ID. Don't send them before you have a contract with an employer "
                "that you checked.")


def _said(rx, part):
    """Does this part of a sentence say it, without a "no" or "never" in front?"""
    return any(not _NO_SUCH.search(part[:m.start()]) for m in rx.finditer(part))


def _asks_money(part):
    if any(_said(rx, part) for rx in _ASKS_MONEY):
        return True
    if _NOT_YOURS.search(part):
        return False
    fee = _said(_A_FEE, part) and _IS_DUE.search(part) and not any(_NONE_OF_IT.search(part[m.end():]) for m in _A_FEE.finditer(part))
    return bool(fee or _said(_ON_THE_WORKER, part))


def _asks_papers(part):
    return any(_said(rx, part) for rx in _ASKS_PAPERS) and not _HAS_THE_JOB.search(part)


def wants_first(text):
    """What an ad wants before there is a job: money, or papers that somebody can misuse. -> list of warnings"""
    sentences = re.split(r"[;!?\n\u2022|]|\.(?=\s|$)", str(text or ""))
    parts = [x for s in sentences for x in re.findall(r".{1,300}", " ".join(s.split()).lstrip("-*\u2013 "))]       # nobody can make it slow
    parts = [x for x in parts if not _WARNS_YOU.search(x)]
    return [warning for asks, warning in ((_asks_money, MONEY_FIRST), (_asks_papers, PAPERS_FIRST)) if any(map(asks, parts))]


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


def warnings(j):
    """What this ad wants before there is a job. Some name the fee in their field for the pay."""
    return wants_first("\n".join(str(j.get(key) or "") for key in ("title", "desc", "salary_box")))


def concerns(j, s):
    """-> list of notes that go against what the user wants."""
    body = f"{j.get('title', '')}. {j.get('location', '')}. {j.get('desc', '')}"
    out = warnings(j)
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
