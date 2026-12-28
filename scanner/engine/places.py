"""Where a job is, and whether the user can take it from where they live."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from linkedin_jobs import BY_TOWN, by_town, says_remote

if TYPE_CHECKING:       # settings.py imports this file, so only a type checker may import it back
    from .settings import Settings

REMOTE_RE = re.compile(r"remote|work from home|\bwfh\b|anywhere|telecommut", re.I)
WORLDWIDE_RE = re.compile(r"worldwide|global(?:ly)?|anywhere in the world", re.I)
US_STATES = ("alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|hawaii|idaho|"
             "illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|"
             "mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|"
             "north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|"
             "south dakota|tennessee|texas|utah|vermont|virginia|washington|west virginia|wisconsin|wyoming|"
             "district of columbia")
# State abbreviations only count after a comma or bar ("Chicago, IL"), so "in" and "or" in plain text don't match.
US_ABBR = (r"(?:(?<=,)|(?<=, )|(?<=\| )|(?<=\|))(?:AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|"
           r"MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)")
# (case-insensitive aliases, case-sensitive aliases). A short list; extend it if you search elsewhere.
COUNTRIES = {
    "united states": (r"united states|(?<!latin )(?<!south )(?<!central )america(?!s)|u\.s\.a?\b|" + US_STATES, r"US|USA|" + US_ABBR),
    "canada": (r"canada|ontario|qu(?:e|\u00e9)bec|british columbia|alberta|manitoba|saskatchewan|nova scotia|"
               r"new brunswick(?!\s*,\s*(?:nj|new jersey)\b)|newfoundland|prince edward island",
               r"(?:(?<=,)|(?<=, ))(?:ON|QC|BC|AB|MB|SK|NS|NB|NL|PE|YT|NT|NU)"),
    "united kingdom": (r"united kingdom|(?<!new )england|scotland|(?<!new south )wales|northern ireland|great britain", r"UK|U\.K\."),
    "ireland": (r"(?<!northern )ireland", ""), "india": (r"india", ""), "germany": (r"germany|deutschland", ""),
    "france": (r"france", ""),
    "australia": (r"australia|new south wales|queensland|tasmania|northern territory",
                  r"(?:(?<=,)|(?<=, )|(?<=\()|(?<=/))(?:NSW|VIC|QLD|TAS|ACT)"),
    "netherlands": (r"netherlands|holland(?!\s*,\s*(?:mi|michigan)\b)", ""),
    "spain": (r"spain|espa\u00f1a", ""), "mexico": (r"(?<!new )mexico|m\u00e9xico", ""), "brazil": (r"brazil|brasil", ""),
    "poland": (r"poland|polska", ""), "singapore": (r"singapore", ""), "philippines": (r"philippines", ""),
    "japan": (r"japan", ""), "israel": (r"israel", ""), "new zealand": (r"new zealand", ""),
    "portugal": (r"portugal", ""), "italy": (r"italy|italia", ""), "sweden": (r"sweden", ""),
    "norway": (r"norway", ""), "denmark": (r"denmark", ""), "finland": (r"finland", ""),
    "switzerland": (r"switzerland", ""), "austria": (r"austria", ""), "belgium": (r"belgium", ""),
    "czech republic": (r"czech republic|czechia", ""), "romania": (r"romania", ""), "hungary": (r"hungary", ""),
    "greece": (r"greece", ""), "turkey": (r"turkey|t\u00fcrkiye|turkiye", ""), "ukraine": (r"ukraine", ""),
    "lithuania": (r"lithuania", ""), "estonia": (r"estonia", ""), "latvia": (r"latvia", ""),
    "bulgaria": (r"bulgaria", ""), "serbia": (r"serbia", ""), "croatia": (r"croatia", ""),
    "luxembourg": (r"luxembourg", ""), "south africa": (r"south africa", ""), "nigeria": (r"nigeria", ""),
    "kenya": (r"kenya", ""), "egypt": (r"egypt", ""), "morocco": (r"morocco", ""),
    "united arab emirates": (r"united arab emirates|dubai|abu dhabi", r"UAE"),
    "saudi arabia": (r"saudi arabia", ""), "china": (r"china", ""), "hong kong": (r"hong kong", ""),
    "taiwan": (r"taiwan", ""), "south korea": (r"south korea|korea, republic", ""), "vietnam": (r"vietnam", ""),
    "thailand": (r"thailand", ""), "malaysia": (r"malaysia", ""), "indonesia": (r"indonesia", ""),
    "pakistan": (r"pakistan", ""), "bangladesh": (r"bangladesh", ""), "sri lanka": (r"sri lanka", ""),
    "argentina": (r"argentina", ""), "chile": (r"chile", ""), "colombia": (r"colombia", ""), "peru": (r"peru", ""),
    "costa rica": (r"costa rica", ""), "uruguay": (r"uruguay", ""), "slovakia": (r"slovakia|slovak republic", ""),
    "slovenia": (r"slovenia", ""), "malta": (r"malta(?!\s*,\s*(?:ny|new york)\b)", ""), "cyprus": (r"cyprus", ""),
    "iceland": (r"iceland", ""), "liechtenstein": (r"liechtenstein", ""),
}
_COMPILED = {k: (re.compile(r"(?<![\w])(?:" + ci + r")(?![\w])", re.I),
                 re.compile(r"(?<![\w])(?:" + cs + r")(?![\w])") if cs else None)
             for k, (ci, cs) in COUNTRIES.items()}
# Job sites send the country as a two-letter code. CA is Canada there, never California.
ISO = {"us": "united states", "ca": "canada", "gb": "united kingdom", "uk": "united kingdom", "ie": "ireland",
       "in": "india", "de": "germany", "fr": "france", "au": "australia", "nl": "netherlands", "es": "spain",
       "mx": "mexico", "br": "brazil", "pl": "poland", "sg": "singapore", "ph": "philippines", "jp": "japan",
       "il": "israel", "nz": "new zealand", "pt": "portugal", "it": "italy", "se": "sweden", "no": "norway",
       "dk": "denmark", "fi": "finland", "ch": "switzerland", "at": "austria", "be": "belgium",
       "cz": "czech republic", "ro": "romania", "hu": "hungary", "gr": "greece", "tr": "turkey", "ua": "ukraine",
       "lt": "lithuania", "ee": "estonia", "lv": "latvia", "bg": "bulgaria", "rs": "serbia", "hr": "croatia",
       "lu": "luxembourg", "za": "south africa", "ng": "nigeria", "ke": "kenya", "eg": "egypt", "ma": "morocco",
       "ae": "united arab emirates", "sa": "saudi arabia", "cn": "china", "hk": "hong kong", "tw": "taiwan",
       "kr": "south korea", "vn": "vietnam", "th": "thailand", "my": "malaysia", "id": "indonesia", "pk": "pakistan",
       "bd": "bangladesh", "lk": "sri lanka", "ar": "argentina", "cl": "chile", "co": "colombia", "pe": "peru",
       "cr": "costa rica", "uy": "uruguay", "sk": "slovakia", "si": "slovenia", "mt": "malta", "cy": "cyprus", "is": "iceland",
       "li": "liechtenstein"}
# In a town that the user listed, these letters mean the user's own country. Not CA: "Fresno, CA" is nearly always California.
_OWN_CODE = {"germany": "DE", "netherlands": "NL", "india": "IN", "israel": "IL", "indonesia": "ID", "argentina": "AR",
             "colombia": "CO", "peru": "PE", "morocco": "MA", "australia": "WA|SA|NT", "slovakia": "SK", "malta": "MT"}


def _named(s):
    return {k for k, (ci, cs) in _COMPILED.items() if ci.search(s) or (cs and cs.search(s))}


def _spell_out(place, hint):
    """'Berlin, DE' -> 'Berlin, Germany' and 'Toronto, ON, CA' -> 'Toronto, ON, Canada'. Unchanged when it is the state or province.
    The job site's country decides first, then a country named elsewhere in the place, then the town."""
    def long(m):
        name, before = BY_TOWN[m.group(1)][0], place[:m.start()]
        known = country_from_hint(hint) or _named(before + place[m.end():])
        meant = _named(name) & known if known else by_town(before, m.group(1))
        return ", " + name if meant else m.group(0)
    return re.sub(rf",\s*({'|'.join(BY_TOWN)})\b", long, place)


def countries_in(s: str, hint: str | None = "") -> set[str]:
    """hint is the job site's own country field. It belongs to the first place."""
    if re.match(r"\s*Ontario, CA\b", s):          # a city in California, or the province written by a Canadian site
        return {"canada", "united states"}
    parts = re.split(r"([|;/])", s)                # each place on its own: "San Jose, CA | Toronto, ON"
    s = "".join(_spell_out(part, "" if i else hint) for i, part in enumerate(parts))
    found = _named(s)
    if re.search(r"north america|\bamericas\b", s, re.I):
        found |= {"united states", "canada"}
    return found


_ABBR = ("alabama AL alaska AK arizona AZ arkansas AR california CA colorado CO connecticut CT delaware DE florida FL georgia GA hawaii HI "
         "idaho ID illinois IL indiana IN iowa IA kansas KS kentucky KY louisiana LA maine ME maryland MD massachusetts MA michigan MI "
         "minnesota MN mississippi MS missouri MO montana MT nebraska NE nevada NV new-hampshire NH new-jersey NJ new-mexico NM new-york NY "
         "north-carolina NC north-dakota ND ohio OH oklahoma OK oregon OR pennsylvania PA rhode-island RI south-carolina SC south-dakota SD "
         "tennessee TN texas TX utah UT vermont VT virginia VA washington WA west-virginia WV wisconsin WI wyoming WY alberta AB "
         "british-columbia BC manitoba MB new-brunswick NB newfoundland-and-labrador NL nova-scotia NS ontario ON prince-edward-island PE "
         "quebec QC saskatchewan SK").split()
REGION_CODE = {name.replace("-", " "): code for name, code in zip(_ABBR[::2], _ABBR[1::2])}
_PROVINCES = ("AB", "BC", "MB", "NB", "NL", "NS", "ON", "PE", "QC", "SK")


def same_region(j: dict, s: Settings) -> bool:
    """Is the job in the state, province or county of one of the user's searches? 'Chicago, Illinois, United States' and 'Evanston, IL'."""
    where = location_text(j)
    for search in s.searches():
        parts = [p.strip() for p in search["location"].split(",")]
        if len(parts) >= 3 and not search["remote"]:
            code = REGION_CODE.get(parts[1].lower(), "")
            if re.search(rf"(?<!\w){re.escape(parts[1])}(?!\w)", where, re.I) or (code and re.search(rf",\s*{code}\b", where)):
                return True
    return False


def state_in(place: str) -> str:
    """The state or province in an address: 'Chicago, IL, US' -> 'IL', 'Toronto, Ontario, Canada' -> 'ON'. '' when it names none."""
    for part in (p.strip() for p in place.split(",")[1:]):
        code = REGION_CODE.get(part.lower(), part[:2] if re.match(r"[A-Z]{2}(?:\W|$)", part) else "")       # "WY 82930" too
        if code in REGION_CODE.values():
            return code
    return ""


def area_of(s: Settings) -> str:
    """Where the user searches, and how far around it."""
    return "; ".join(f"{x['location']} {x['distance'] or ''}" for x in s.searches() if not x["remote"])


def _town_and_state(place):
    """'Leeds, England' -> 'leeds|'. 'Chicago, IL' -> 'chicago|IL'."""
    return f"{town_of(place).lower()}|{state_in(place)}"


def _is_town(place):
    """"Ontario, Canada" is none: it starts with a country or a province, and no state code follows."""
    return not countries_in(town_of(place)) or place.count(",") > 1 or re.search(r",\s*[A-Z]{2}$", place)


def mark_near(jobs: list[dict], s: Settings, memory: dict) -> None:
    """LinkedIn and NHS Jobs check the distance, the employers' own sites don't. So a town where those two found work within the
    user's distance counts as near for every other site too, also across a state line. memory keeps the towns between scans."""
    area = area_of(s)
    found = set()
    for j in jobs:
        distance_checked = j.get("in_range") and j["source"] in ("linkedin", "nhs-jobs")
        if distance_checked and j["location"] and _is_town(j["location"]):
            found.add(_town_and_state(j["location"]))
    towns = found | set(memory.get("towns", []) if memory.get("area") == area else [])
    memory.update(area=area, towns=sorted(towns))
    for j in jobs:
        town, state = _town_and_state(j["location"]).rsplit("|", 1)
        states = {t.rsplit("|", 1)[1] for t in towns if t.rsplit("|", 1)[0] == town}
        in_canada = state == "CA" and states & set(_PROVINCES)      # "Toronto, CA" is a country, "Fresno, CA" is a state
        if town and states and not j.get("in_range") and (not state or state in states or "" in states or in_canada):
            j["in_range"] = True


def town_of(location: str) -> str:
    """'Leeds, England' -> 'Leeds'. LinkedIn also has areas: 'Greater Toronto Area, Canada', 'New York City Metropolitan Area'."""
    first = re.split(r"[,|(]", location)[0].strip()         # "Chicago | Hybrid" too
    bare = re.sub(r"^Greater\s+|\s+(?:City )?(?:Metropolitan|Metro) Area$|\s+Area$|\s+Metroplex$", "", first, flags=re.I).strip()
    return bare or first


def country_from_hint(hint: str | None) -> set[str]:
    """A country field from a job site ('CA', 'Canada') -> set of country names."""
    hint = str(hint or "").strip()
    if len(hint) == 2:
        return {ISO[hint.lower()]} if hint.lower() in ISO else set()
    return countries_in(hint)


def location_text(j: dict) -> str:
    return " | ".join([j.get("location", "")] + list(j.get("extra_loc") or []))


_BUILDING = re.compile(r"\s-\s|\b(?:cent(?:er|re)|tower|building|bldg|campus|hospital|clinic|office|headquarters|hq|plant|store|branch|"
                       r"school|floor|hall|site|warehouse|facility|depot|terminal|pavill?ion|main|institute|group)\b", re.I)


def names_a_building(j: dict) -> bool:
    """A big employer often writes the building and not the town: "HM West - Main Hospital Building". The user named this employer, so it
    is probably near."""
    loc = j.get("location") or ""
    return bool(j.get("chosen") and "," not in loc and _BUILDING.search(loc))


def place_unknown(j: dict) -> bool:
    """True when the listing names no place yet ('', '2 Locations', a building). The full posting has to settle it."""
    loc = (j.get("location") or "").strip()
    return not loc or bool(re.search(r"\d+\s+locations?", loc, re.I)) or names_a_building(j)


def _abroad(s, where, hint, there):
    """Are the countries that the place names all other ones than the user's? London, Ontario is not London, England."""
    home = s.remote_country if s.remote_country in COUNTRIES else None
    if not home or not there or home in there:
        return False
    own = _OWN_CODE.get(home)
    if own and re.search(rf",\s*(?:{own})\b", where) and not re.search(r"(?i:united states)|\bUSA?\b", where):
        return not country_from_hint(hint) <= {home}        # Perth, WA is not in Washington
    return True


def _on_site(j, s, said):
    """A job that is not in a searched town and not remote. said: what the ad says about remote work. -> (ok, note or None)."""
    if said is False:
        return False, None                              # listed for a whole country, but the text says on-site or hybrid
    if s.allow_remote and s.remote_country and (j.get("location") or "").strip().lower() == s.remote_country:
        return True, "listed for the whole country, so probably remote: check the posting"
    if s.allow_remote and j.get("maybe_remote") and not j.get("desc"):
        return True, "found in a search for remote work, check that it is"
    if place_unknown(j) and not j.get("extra_loc"):
        if names_a_building(j):
            return True, f"the ad names a building ({j['location']}) and not the town, so check where it is"
        return True, "location unknown, check the posting"
    return False, None


def _open_to_country(j, s, where, found):
    """A remote job: is it open to the user's country? found: the countries it names. -> (ok, note or None)."""
    want = s.remote_country
    if not want:
        return True, None
    if want in COUNTRIES:
        if found:
            return want in found, None
    elif re.search(re.escape(want), f"{where} | {j.get('country_hint') or ''}", re.I):
        return True, None
    elif found:
        return False, None
    if WORLDWIDE_RE.search(where):
        return True, None
    return True, "remote country unknown, check the posting"


def eligible(j: dict, s: Settings) -> tuple[bool, str | None]:
    """Can the user take this job, going by place? -> (ok, note or None). Unknown is never a no."""
    where, hint = location_text(j), j.get("country_hint")
    there = countries_in(where, hint)
    abroad = _abroad(s, where, hint, there)
    if s.places and s.places.search(where) and not abroad:
        return True, None
    if j.get("in_range") and not s.strict_places and not abroad:
        searched = s.places_listed and j.get("source") in ("linkedin", "nhs-jobs")     # else it is an employer that the user picked by hand
        return True, "inside your search distance, but the town is not in your list" if searched else None
    said = says_remote(j.get("title", ""), j.get("location", ""), j.get("desc") or "")
    named_remote = said is not False and (REMOTE_RE.search(where) or REMOTE_RE.search(j.get("title", "")))
    if not (s.allow_remote and (j.get("remote_search") or named_remote)):
        return _on_site(j, s, said)
    return _open_to_country(j, s, where, there | country_from_hint(hint))
