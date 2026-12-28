"""Is it a contract, how long is it, and can it turn permanent?"""
from __future__ import annotations

import re

CONTRACT_TYPE = re.compile(r"contract|temporary|\btemp\b|fixed[- ]term|freelance|c2c|seasonal|casual|\bbank\b|per diem|\bprn\b|locum|agency", re.I)
# "Contract administrator" is a permanent job about contracts.
_TITLE = re.compile(r"\b(?:contractor|temporary|temp|c2c|fixed[- ]term|ftc|locum|casual|per diem|prn|relief|supply teacher|"
                    r"(?:maternity|parental|paternity|sickness) (?:leave )?cover)\b|\(bank\)|\bbank (?:staff|nurse|worker|shifts?|\w+ nurse)\b|"
                    r"\bcontract\b(?! (?:admin|manag|special|coordin|analyst|negotiat|law|officer|execut|assist|support|clean))|"
                    r"contract[- ]to[- ](?:hire|perm)", re.I)
_DESC = re.compile(
    r"contract[- ](?:position|role|opportunity|assignment|to[- ]hire|to[- ]perm)"
    r"|temporary (?:position|role|assignment|full[- ]time|part[- ]time|post)\b"
    r"|(?:fixed|limited|specified|maximum)[- ]term (?:contract|position|role|post|appointment|until|for|of)|fixed[- ]term,"
    r"|\b\d+[- ](?:month|week) (?:contract|assignment|engagement|term|ftc|fixed)|specified purpose contract"
    r"|(?:w2|c2c|1099) contract|contract (?:duration|length|term)\s*:(?!\s*permanent)|(?:is|be) a (?:contract|temporary|casual)\b"
    r"|(?:maternity|parental|paternity) (?:leave )?cover\b|zero[- ]hours? contract"
    r"|(?:casual|per diem|prn|bank|relief|as[- ]needed) (?:position|role|basis|post|contract|shifts?|work\b)"
    r"|\bon a (?:casual|bank|relief|per diem|temporary) basis", re.I)
_NOT = re.compile(r"\b(?:no|not|isn't|without|never)\b[^.;\n]{0,25}$", re.I)
_TO_PERM = re.compile(
    r"contract[- ]to[- ](?:hire|perm\w*)|temp(?:orary)?[- ]to[- ](?:hire|perm\w*)|(?:possibility|option|opportunity|potential)"
    r" (?:of|for) (?:conversion|permanent|full[- ]time)|convert(?:ed)? to (?:a )?(?:permanent|full[- ]time)", re.I)
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
          "ten": 10, "eleven": 11, "twelve": 12, "eighteen": 18}
_N = r"\d+(?:\.\d+)?|" + "|".join(_WORDS)
_DUR = re.compile(rf"\b({_N})\s*(?:\(\d+\))?\s*(?:\+|plus)?\s*(?:(?:-|\u2013|to)\s*(?:{_N})\s*)?[- ]?(month|mo|year|yr)s?\b", re.I)
_CTX = re.compile(r"contract|term\b|duration|assignment|engagement|temporary|\btemp\b|length|initial|project", re.I)
_EXPERIENCE = re.compile(r"^\W*(?:of\s+)?(?:\w+\s+){0,2}(?:experience|exp\b)|^\W*in (?:an?|the)?\s*(?:\w+\s+){0,2}"
                         r"(?:role|field|industry|position|environment)", re.I)
_LONG = re.compile(r"long[- ]term (?:contract|assignment|engagement|role)|ongoing contract|indefinite", re.I)


def is_contract(j):
    """Temporary in any form: contract, fixed term, bank, casual, cover. Uses the employment type, the title and the text. LinkedIn
    only says full or part time, so its own field doesn't settle it."""
    kind = str(j.get("type") or "")
    if CONTRACT_TYPE.search(kind):
        return True
    if re.search(r"permanent|regular", kind, re.I):
        return False
    text = j.get("desc", "")
    return bool(_TITLE.search(j.get("title", "")) or any(not _NOT.search(text[max(0, m.start() - 40):m.start()]) for m in _DESC.finditer(text)))


def can_turn_permanent(j):
    return bool(_TO_PERM.search(f"{j.get('title', '')} {j.get('type') or ''} {j.get('desc', '')}"))


def contract_months(s):
    """Length in months from wording like '6 month contract' or 'Term: 1 year', else None.
    A number only counts near contract wording, never when it describes experience ('10 years experience')."""
    s = s or ""
    for m in _DUR.finditer(s):
        if _EXPERIENCE.search(s[m.end():m.end() + 45]) or not _CTX.search(s[max(0, m.start() - 70):m.end() + 30]):
            continue
        raw = m.group(1).lower()
        n = float(_WORDS.get(raw, 0) or raw)    # a range like '6 to 12 months' only guarantees the low end
        return n * 12 if m.group(2).lower() in ("year", "yr") else n
    return 999.0 if _LONG.search(s) else None
