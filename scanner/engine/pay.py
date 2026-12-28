"""Reads pay from a posting. It would rather say 'not posted' than guess: a wrong number hides a good job."""
from __future__ import annotations

import re

from .signals import ANY_FEE, COST, FEE, YOU_PAY

# 59 500 | 90,000.50 | 6,00,000 | 3.500,00 | 90.000 | 15,50 | 90000.50
_NUM = (r"\d{1,3}(?:[ \u00a0\u202f'\u2019]\d{3})+(?:[.,]\d{2})?(?!\d|[,.]\d)|"
        r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|"
        r"\d{1,2}(?:,\d{2})+,\d{3}|"
        r"\d{1,3}(?:\.\d{3})+,\d{2}(?!\d)|"
        r"\d{1,3}(?:\.\d{3})+(?![\d.])|"
        r"\d+,\d{1,2}(?!\d)|"
        r"\d+(?:\.\d+)?")
# Currencies written as a code, and roughly how many of them make a dollar.
MORE_MONEY = {"SEK": 10, "NOK": 11, "DKK": 7, "PLN": 4, "CZK": 23, "HUF": 360, "RON": 5, "ZAR": 18, "AED": 4, "SAR": 4, "QAR": 4, "ILS": 4, "TRY": 30,
              "BRL": 5, "MXN": 18, "PHP": 57, "MYR": 5, "THB": 35, "HKD": 8, "TWD": 32, "JPY": 150, "KRW": 1350, "KES": 130,
              "NGN": 1500, "PKR": 280, "ISK": 130}
_CUR = (r"[Ee]uros?|(?:USD|CAD|AUD|NZD)\s?\$|US\s?\$|CA\s?\$|CDN\s?\$|CAD\s?\$|C\$|AU\s?\$|A\$|NZ\s?\$|"
        r"\$|\u00a3|\u20ac|\u20b9|USD|CAD|CDN|AUD|NZD|EUR|GBP|CHF|INR|SGD|" + "|".join(MORE_MONEY))
_TO = r"\s*(?:-|\u2013|\u2014|(?i:to|and|through|rising to|up to|bis(?: zu)?|und))\s*"
_UNIT = r"(?:(?i:p[./]?[ahdw])\b|pcm\b|/|per\b)"      # may touch the number: 30,000pa, 12.60ph, 300p/d


def _amount(n):
    """One amount, with its groups numbered: c = currency before, n = number, k = thousands, d = currency after."""
    return (rf"(?P<c{n}>{_CUR})?\s*(?P<n{n}>{_NUM})(?![\d,.]*\d)\s*(?P<k{n}>[kK](?![a-zA-Z]))?(?:(?![a-zA-Z])|(?={_UNIT}|{_CUR}))\s*"
            rf"(?P<d{n}>(?:{_CUR})(?![a-zA-Z\d]))?")


_SINGLE = re.compile(r"(?<![\w.,])" + _amount(1))
_CODES = {"us$": "USD", "usd$": "USD", "usd": "USD", "ca$": "CAD", "c$": "CAD", "cdn$": "CAD", "cad$": "CAD", "cad": "CAD", "cdn": "CAD",
          "aud$": "AUD", "au$": "AUD", "a$": "AUD", "aud": "AUD", "nzd$": "NZD", "nz$": "NZD", "nzd": "NZD",
          "\u00a3": "GBP", "gbp": "GBP", "\u20ac": "EUR", "eur": "EUR", "euro": "EUR", "euros": "EUR", "chf": "CHF",
          "\u20b9": "INR", "inr": "INR", "sgd": "SGD", **{c.lower(): c for c in MORE_MONEY}}
PER_DOLLAR = {"INR": 85, **MORE_MONEY}      # for the check whether a number can be a year's pay
SYMBOL = {"GBP": "\u00a3", "EUR": "\u20ac", "CHF": "CHF "}

PER_YEAR = {"hour": 2080, "day": 260, "week": 52, "two weeks": 26, "month": 12, "year": 1}
_PERIODS = [        # in English, and as German, French, Dutch and Spanish ads say it
    ("two weeks", r"bi-?weekly|fortnightly|(?:/|per|a) fortnight|every (?:two|2) weeks|(?:/|per )\s*pay period"),
    ("hour", r"(?:/|per|an?)\s*(?:hr|hour)\b|hourly|p[./]?h\b|/\s*h\b|"
             r"(?:/|pro|je)\s*(?:std|stunde)\b|de l['\u2019]heure|per uur\b|(?:por|la) hora\b"),
    ("day", r"(?:/|per|a)\s*day\b|daily|p[./]?d\b"),
    ("week", r"(?:/|per|a)\s*(?:wk|week)\b|weekly|p[./]?w\b"),
    ("month", r"(?:/|per|a)\s*(?:mo|mth|month)\b|monthly|pcm\b|"
              r"(?:/|pro|im)\s*monat\b|monatlich|monatsgehalt|(?:/|par)\s*mois\b|per maand\b|al mes\b"),
    ("year", r"(?:/|per|a)\s*(?:yr|year|annum)\b|annual(?:ly)?|annuali[sz]ed|yearly|p(?:/|\.?\s?)a\b\.?|"
             r"(?:/|pro|im)\s*jahr\b|j\u00e4hrlich|jahres\w+|(?:/|par)\s*an\b|per jaar\b|al a\u00f1o\b"),
]
_PER = r"(?i:\s*(?=[/a-z])(?:" + "|".join(rx for _, rx in _PERIODS) + r")(?:(?<=\.[hdw])\.)?)?"   # "$50/hr to $60/hr", "30,000pa - 35,000pa"
_RANGE = re.compile(r"(?<![\w.,])" + _amount(1) + _PER + _TO + _amount(2))
# The figure is for full-time hours: "30,000 FTE", "30,000 per annum pro rata", "FTE salary: 30,000". After a figure "FTE" has to end
# the phrase: "FTE equivalent 30,000" and "FTE 22.5 hours a week" (blanked to spaces by then) are about something else.
_FTE = r"(?:FTE|WTE|full[\s-]?time equivalent)"
_FULL_AFTER = re.compile(_PER + rf"[\s,(\-\u2013]*(?:(?:pro[\s-]?rata[\s,(]*)?(?:based on )?(?P<fte>{_FTE}\b)(?: (?:equivalent|salary)\b)?"
                         rf"(?! {{3}})(?=\s*(?:$|[.,;)(|\n+]|plus\b))(?!\s*(?:{_CUR}))|pro[\s-]?rata\b)", re.I)
_FULL_BEFORE = re.compile(rf"(?<![\d%])(?<![\d%] )(?<!% of ){_FTE}\)?(?:\s+(?:salary|pay|rate))?(?:\s+(?:of|is))?\s*:?\s*$", re.I)
# A period only counts when it touches the amount, apart from words like "CAD" or "gross".
_FILLER = r"^(?:[\s,(+*]|CAD|USD|CDN|AUD|GBP|EUR|gross|base|salary|pay|DOE|total|bruttojahresgehalt|brutto|bruto|bruts?)*"
_AFTER = [(name, re.compile(_FILLER + r"(?:" + rx + r")", re.I)) for name, rx in _PERIODS]
_BEFORE = [(name, re.compile(r"(?:" + rx + r")", re.I)) for name, rx in
           _PERIODS + [("day", r"day rate"), ("hour", r"rate per hour")]]
# "2 days a week in the office" and "40 hours per week" are about time, not pay.
_SCHEDULE = re.compile(
    r"(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven)(?:\s*(?:-|\u2013|to)\s*\d+)?\+?\s*(?:[a-z-]+\s+){0,3}?"
    r"(?:days?|hours?|hrs?|times?|shifts?)\s*(?:a|per|/|each|every)\s*(?:day|week|wk|month|year)\b"
    r"|\b(?:once|twice)\s+(?:a|per)\s+(?:day|week|month|year)\b", re.I)
_BASE_WORDS = (r"salary|salaries|compensation|\bpay\b|pays|\bbase\b|\brate\b|wage|wages|remuneration|earn|\bote\b|hiring range|"
               r"gehalt|verg\u00fctung|stundenlohn|salaire|salaris|salario")
_EXTRA_WORDS = (r"bonus|allowance|stipend|reimburse\w*|budget|tuition|sign(?:ing|-on)|referral|relocation|equity|"
                r"rrsp|401\s*\(?k|pension|benefit|insurance|coverage|training|learning|wellness|commission|funding|"
                r"differential|shift premium|salary packaging|repayment|forgiveness|on-call (?:pay|rate)|voucher|contribut\w+|"
                r"raised|revenue|sales|grant|award|savings?|assets|portfolio|budgets?|deductible|discount|credit|"
                r"zuschuss|zulage|pr\u00e4mie|umsatz|weiterbildung|"
                r"primes? (?:d[eu]\b|d['\u2019]|(?:mensuel|annuel|trimestriel|exceptionnel)le|variable|:)")
_BASE = re.compile(_BASE_WORDS, re.I)
_WORDS = re.compile(rf"(?P<extra>{_EXTRA_WORDS})|(?P<base>{_BASE_WORDS})", re.I)
_EXTRA_AFTER = re.compile(r"^[\s,)]*(?:(?:/|per|an?)\s*(?:year|yr|annum|month|day|hour|hr|week)|annual(?:ly)?|yearly)?[\s,)]*"
                          rf"(?:(?!and\b|plus\b|with\b)[a-z&-]+\s+){{0,2}}?(?:{_EXTRA_WORDS})", re.I)
_NOT_MONEY = re.compile(r"^\s*\+?\s*(?:million|billion|mm\b|m\b|b\b|bn\b|users?|employees|customers|people|staff|devices|"
                        r"endpoints|clients|members|records|rows|companies|students|patients|locations|%)", re.I)
_PER_DIEM = re.compile(r"per diem\W{0,3}(?:of|rate|is)?\W{0,3}$", re.I)      # "Per diem $100/day", but not "Per diem RN: $55 an hour"
# An amount that goes the other way: "You pay \u00a335 for your DBS check", "a \u00a350 deposit", "\u00a310 a week is deducted for the uniform".
_OWN = r"(?:(?:your|their|the|an?|own|enhanced|basic) )*"
_ALMOST = r"(?: (?:us|for|towards|an?|the|your|own|one-off|small|(?:non-)?refundable|initial|enhanced|basic|just|only|about|around|up to))*"
_COST_BEFORE = re.compile(rf"{YOU_PAY}{_ALMOST}(?: (?:{COST}|{FEE})(?: of)?)?\s*\(?$|\bpay(?:ing)? for {_OWN}{COST}\s*\(?$", re.I)
_FEE_BEFORE = re.compile(rf"\b(?:{FEE}|{COST} (?:costs?|is charged at))(?: (?:of|is|are|will be|costs?))?"
                         r"(?: (?:just|only|about|up to))?\s*[:(]?\s*$", re.I)
_ANY_FEE_BEFORE = re.compile(rf"\b{ANY_FEE}(?: (?:of|is|are|will be|costs?))?(?: (?:just|only|about|up to))?\s*[:(]?\s*$", re.I)
_COST_AFTER = re.compile("|".join((
    rf"^\s*\)?\s*(?:(?:one-off|(?:non-)?refundable|returnable|small|initial|upfront) )*{FEE}",
    rf"^\s*\)?\s*(?:for|towards|to cover) {_OWN}{COST}",
    r"^\s*to (?:secure (?:your|a|the)|register(?! (?:your|an) interest))\b",
    rf"^{_PER}[\s,)]*(?:(?:is|are|will be) )?(?:deducted|taken from|payable by you|paid by you)\b")), re.I)
_BY_THE_HOUR = re.compile(r"^\s*(?:/|per|an?)\s*(?:h|hr|hour|year|yr|annum)\b|^\s*p[./]?[ah]\b", re.I)
_ODD_UNIT = re.compile(r"^\s*(?:/|per|an?)\s*(?:shift|visit|night|lesson|session|class|mile|km|kilomet|"
                       r"delivery|piece|unit|call|client|project)", re.I)
_OPEN_TOP = re.compile(r"(?:from|starting (?:at|from)|starts (?:at|from)|minimum(?: of)?|at least|min\.?|"
                       r"starting (?:base )?(?:salary|pay|wage|rate|compensation)(?: is| of)?)\s*:?\s*$", re.I)
# "+" after a figure means "or more", unless it only adds something on top.
_PLUS = re.compile(r"\s*\+(?!\s*(?:(?!and\b|plus\b|with\b)[a-z0-9%.&-]+\s+){0,2}?(?:super(?:annuation)?|benefits?|pension)\b)", re.I)
_UP_TO = re.compile(r"(?:up to|maximum(?: of)?|max\.?|as much as|bis zu)\s*:?\s*$", re.I)
_WEEK_HOURS = re.compile(r"(\d{1,2}(?:\.\d+)?)\s*(?:(?:-|\u2013|to)\s*(\d{1,2}(?:\.\d+)?)\s*)?\+?\s*(?:hours?|hrs?)\s*"
                         r"(?:(?:a|per|/|each|every)\s*(?:week|wk)\b|weekly)", re.I)
_DAY_HOURS = re.compile(r"(\d{1,2}(?:\.\d+)?)[\s-]*(?:hours?|hrs?)(?:\s*(?:(?:a|per|/|each|every)\s*day\b|daily)|[\s-]+(?:day|shift)s?\b)|"
                        r"\bhours (?:a|per) day:\s*(\d{1,2}(?:\.\d+)?)", re.I)
_CLAUSE = re.compile(r"[;\n\u2022|]|\.(?=\s|$)|[!?]")


def number(s):
    """'90,000', '90.000', '90000' or 90000 -> 90000.0. '15,50' -> 15.5. None when it isn't a number."""
    if isinstance(s, (int, float)) and not isinstance(s, bool):
        return float(s)
    m = re.search(_NUM, str(s or ""))
    if not m:
        return None
    n = re.sub(r"[\s'\u2019]", "", m.group(0))
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d{2})?|\d+,\d{1,2}", n):     # a comma for the cents, as in much of Europe
        return float(n.replace(".", "").replace(",", "."))
    return float(n.replace(",", ""))


def _thousands(raw, k):
    n = number(raw)
    return n * 1000 if k and n < 1000 else n


def _currency(*marks):
    for m in marks:
        code = _CODES.get(re.sub(r"\s", "", m or "").lower())
        if code:
            return code
    return None


def _period(after, before):
    for name, rx in _AFTER:
        if rx.search(after):
            return name
    hits = [(m.end(), name) for name, rx in _BEFORE for m in rx.finditer(before)]
    return max(hits)[1] if hits else None


def _guess_period(low, high):
    """Nothing said: a small number is hourly, a big one is yearly, the middle is unclear."""
    return "hour" if 10 <= low and high < 300 else "year" if low >= 20000 else None


def _record(low, high, currency, period, raw, home, open_top=False):
    """The pay record, or None when the numbers make no sense as pay."""
    if low is None or high is None or low <= 0 or high < low:
        return None
    p = period or _guess_period(low, high)      # a period that is written down is believed, or the number isn't pay
    if not p or high > low * 6:
        return None
    least = 3000 * PER_DOLLAR[currency] if currency in PER_DOLLAR else 8000
    most = 2_000_000 * PER_DOLLAR.get(currency, 1)
    if not least <= high * PER_YEAR[p] <= most:
        return None
    return {"low": low, "high": high, "currency": currency, "period": p, "raw": re.sub(r"\s+", " ", raw).strip(),
            "annual_low": low * PER_YEAR[p], "annual_high": high * PER_YEAR[p],
            "comparable": currency in (None, home), "open_top": open_top}


def _from_fields(s, home):
    """Pay that the job site sent as separate fields."""
    if not isinstance(s, dict):
        return None
    low, high = number(s.get("min")), number(s.get("max"))
    low, high = low or high, high or low
    interval = str(s.get("interval") or "").lower()
    period = "two weeks" if re.search(r"bi-?week|fortnight|two.week", interval) else next(
        (p for p in ("hour", "day", "week", "month", "year") if p in interval), None)
    cur = str(s.get("currency") or "").upper() or None
    raw = f"{s.get('min')} to {s.get('max')} {cur or ''} {s.get('interval') or ''}"
    return _record(low, high, cur, period or ("year" if low and low >= 1000 else None), raw, home,
                   open_top=bool(number(s.get("min")) and not number(s.get("max"))))


def _clause(src, start, end):
    """The sentence around src[start:end], as (before, after)."""
    before, after = src[max(0, start - 70):start], src[end:end + 60]
    cut = [m.end() for m in _CLAUSE.finditer(before)]
    stop = _CLAUSE.search(after)
    line = before[cut[-1]:] if cut else before
    if not line.strip(" -*\u2022"):                       # the amount starts its line: the heading above it counts
        heading = src[:start].rstrip(" -*\u2022\n").rsplit("\n", 1)[-1]
        line = heading if len(heading) <= 60 else line
    return line, after[:stop.start()] if stop else after


def _a_cost(before, after):
    """Does the worker pay this, or is it for something like a check or a uniform? before, after: the sentence around the amount."""
    if _COST_AFTER.search(after):
        return True
    if _ANY_FEE_BEFORE.search(before) and not _period(after, ""):       # "Fee: \u00a3200 per day" is pay, "a fee of \u00a335" is none
        return True
    by_the_hour = _BY_THE_HOUR.search(after)        # "No joining fee \u00a312 an hour" and "Starters pay \u00a312 an hour" are pay
    return bool((_FEE_BEFORE.search(before) or _COST_BEFORE.search(before)) and not by_the_hour)


def _candidates(src, home, prefer, avoid, trusted):
    taken = []
    for rx, is_range in ((_RANGE, True), (_SINGLE, False)):
        for m in rx.finditer(src):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            g = m.groupdict()
            marks = [g.get(x) for x in ("d2", "d1", "c2", "c1")]
            before, after = _clause(src, m.start(), m.end())
            if _NOT_MONEY.search(after) or _a_cost(before, after):
                continue
            nearest = None
            for w in _WORDS.finditer(before):
                nearest = w.lastgroup
            says_pay = nearest == "base" or trusted
            if _ODD_UNIT.search(after) or _PER_DIEM.search(before) or re.match(r"\s*(?:/|per|a)\s*day\W{0,3}per diem", after, re.I):
                continue            # "per shift" says nothing about a year
            if not trusted and (nearest == "extra" or (_EXTRA_AFTER.search(after) and not (is_range and nearest == "base"))):
                continue            # "Salary: 31,000 to 37,500 pension" is a salary all the same
            k2 = g.get("k2")
            one = _period(src[m.end("k1" if g["k1"] else "n1"):m.start("n2")], "") if is_range else None     # "30,000pa - ..."
            period = _period(after, "") or one or _period(after, before)
            if one and one != period:
                continue            # "600pw - 2,600pcm" is two ways to pay, not a range
            named = (is_range or trusted) and says_pay and re.search(r"[,.]", g["n1"]) and period      # "Salary: 32,000 to 38,000 per annum"
            if not any(marks) and not named and not (is_range and (k2 or g.get("k1")) and says_pay):
                continue            # "100 to 200 employees" and "50k to 100k users" are not pay
            if not is_range and not (period or says_pay):
                continue            # a lone "$5,000" could be anything
            shared = k2 if is_range and (number(g["n1"]) or 0) <= (number(g["n2"]) or 0) else None        # "50 to 60k", but not "$800 to $1.2k"
            low = _thousands(g["n1"], g["k1"] or shared)
            high = _thousands(g["n2"], k2 or g["k1"]) if is_range else low
            p = _record(low, high, _currency(*marks, *re.findall(r"^\s*(USD|CAD|AUD|NZD)\b", after)), period, m.group(0) + _tail(period, after), home,
                        open_top=not is_range and bool(_OPEN_TOP.search(before) or _PLUS.match(after)))
            if not p:
                continue
            p["up_to"] = not is_range and bool(_UP_TO.search(before))
            said = _FULL_AFTER.match(src, m.end())
            full = "fte" if _FULL_BEFORE.search(before) or said and said["fte"] else "pro rata" if said else None
            p["full_time"] = None if p["period"] in ("hour", "day") else full
            taken.append(m.span())
            sentence = before + m.group(0) + after
            p["_score"] = (not (avoid and avoid.search(sentence)), bool(prefer and prefer.search(sentence)),
                           p["comparable"], is_range, says_pay)
            yield p


def _tail(period, after):
    """Keep the period words in the quote, so the reader sees what the posting said."""
    if not period:
        return ""
    m = next((r for r in (rx.search(after) for _, rx in _AFTER) if r), None)
    return m.group(0) if m else ""


def week_hours(j):
    """The hours a week that the posting states, or None. A few hours in the text of a full-time job are about something else."""
    found = [float(b or a) for a, b in _WEEK_HOURS.findall(f"{j.get('title', '')}\n{j.get('desc', '')}")]
    hours = max((h for h in found if 5 <= h <= 48), default=None)
    return None if hours and hours < 30 and "full" in str(j.get("type") or "").lower() else hours


def day_hours(j):
    """The hours of a paid day as the posting says them, at most 7.5. None when it doesn't say."""
    said = [float(a or b) for a, b in _DAY_HOURS.findall(f"{j.get('title', '')}\n{j.get('desc', '')}")]
    said = [h for h in said if 1 <= h <= 12]       # "24 hours a day" is when the place is open
    return min(said + [7.5]) if said else None


def find_pay(j, home="USD", prefer=None, avoid=None):
    """-> {low, high, currency, period, raw, annual_low, annual_high, comparable, open_top, up_to, full_time, hours_week} or None.
    currency is None when the posting only says '$'. comparable is False when it is in another currency.
    open_top means only a starting figure was given. full_time is "fte" or "pro rata" when the figure may be the
    full-time one. hours_week is set when hourly pay was turned into a year with the posting's own hours."""
    p = _find(j, home, prefer, avoid)
    hours = week_hours(j) if p and p["period"] == "hour" else None
    if hours:
        p.update(hours_week=hours, annual_low=p["low"] * hours * 52, annual_high=p["high"] * hours * 52)
    return p


def _find(j, home, prefer, avoid):
    p = _from_fields(j.get("salary_struct"), home)
    if p:
        return p
    for src, trusted in ((j.get("salary_box"), True), (j.get("title"), False), (j.get("desc"), False)):
        src = _SCHEDULE.sub(lambda m: " " * len(m.group(0)), str(src or ""))
        found = list(_candidates(src, home, prefer, avoid, trusted))
        if found:
            best = max(found, key=lambda c: c["_score"])    # max keeps the first of equal scores
            best.pop("_score")
            return best
    return None


def rate_label(p, home="USD"):
    """Part-time, where a year's pay would be a guess: the hour or the day is shown."""
    code = p["currency"] or home
    sign = SYMBOL.get(code) or (f"{code} " if code in PER_DOLLAR else "$")
    prefix = "from " if p.get("open_top") else "up to " if p.get("up_to") else ""
    amounts = " to ".join(dict.fromkeys(f"{sign}{n:,.2f}" for n in (p["low"], p["high"])))
    unit = "a day" if p["period"] == "day" else "an hour"
    note = "" if p["comparable"] else f" ({code}, not compared with your floor)"
    return f"{prefix}{amounts} {unit}{note}"


def pay_label(p, home="USD"):
    code = p["currency"] or home
    sign = SYMBOL.get(code) or (f"{code} " if code in PER_DOLLAR else "$")
    if p["annual_low"] == p["annual_high"]:
        label = f"{sign}{p['annual_low']:,.0f} a year"
    else:
        label = f"{sign}{p['annual_low']:,.0f} to {sign}{p['annual_high']:,.0f} a year"
    if p.get("open_top") or p.get("up_to"):
        label = ("from " if p.get("open_top") else "up to ") + label
    if p.get("hours_week") not in (None, 40):
        label += f" at {p['hours_week']:g} hours a week"
    if not p["comparable"]:
        return f"{p['raw']} ({p['currency']}, not compared with your floor)"
    return label if p["period"] == "year" else f"{label} (listed as {p['raw']})"
