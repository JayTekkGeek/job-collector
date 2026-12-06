"""Jay's criteria, read from config/filters.yml. Filters loosely: anything that
can't be checked is kept and flagged so the daily scan makes the final call."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

from .models import Listing
from .normalize import clean_company, clean_title

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


def load_filters(path: Path | None = None) -> dict:
    with open(path or CONFIG_DIR / "filters.yml", encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=4096)
def _phrase_re(phrase: str) -> re.Pattern:
    p = re.escape(phrase.strip().lower()).replace(r"\ ", r"[\s\-/]+")
    return re.compile(rf"(?<![a-z0-9]){p}(?![a-z0-9])", re.I)


def has_phrase(text: str, phrases) -> str | None:
    """First phrase found in text as whole words, else None."""
    if not text:
        return None
    for ph in phrases or []:
        if _phrase_re(str(ph)).search(text):
            return str(ph)
    return None


# ---- role type & level -------------------------------------------------------

def classify_role(title: str, cfg: dict) -> tuple[str | None, str]:
    """Returns (role_type, reason). role_type is None when the title is dropped."""
    t = clean_title(title)
    bad = has_phrase(t, cfg.get("exclude_titles"))
    if bad:
        return None, f"title excluded ({bad})"
    for role_type, phrases in (cfg.get("role_types") or {}).items():
        if has_phrase(t, phrases):
            return role_type, ""
    return None, "title not a target role"


_NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
              "eight": 8, "nine": 9, "ten": 10, "a couple of": 2, "a few": 2}
_YEARS_RE = re.compile(
    r"(?P<pre>at least|minimum(?: of)?|min\.?|over|more than)?\s*"
    r"(?P<a>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\s*"
    r"(?:\+|plus)?\s*(?:(?:-|–|—|to)\s*(?P<b>\d{1,2})\s*\+?\s*)?"
    r"(?:\(\d{1,2}\)\s*)?(?:\+\s*)?(?:years?|yrs?)\b(?P<post>[^.;\n]{0,80})",
    re.I,
)
_EXP_CONTEXT = re.compile(r"experience|exp\b|in (?:a |an )?(?:customer|client|account|saas|b2b|role|similar|email|lifecycle|crm|marketing|sales|tech)|working|background|of (?:customer|client|account|saas|b2b|professional|relevant|related|direct|hands|proven|progressive|work)", re.I)


def extract_years(text: str) -> tuple[int | None, str]:
    """Most demanding 'N years of experience' ask in the text: (min years, raw phrase)."""
    if not text:
        return None, ""
    best: tuple[int, str] | None = None
    for m in _YEARS_RE.finditer(text):
        a = m.group("a").lower()
        n = int(a) if a.isdigit() else _NUM_WORDS.get(a)
        if n is None or n == 0 or n > 15:
            continue
        window = text[max(0, m.start() - 40): m.end()]
        if not _EXP_CONTEXT.search(window):
            continue
        # skip "company founded 10 years ago" and similar
        if re.search(r"\b(ago|old|history|anniversary|founded|in business)\b", m.group("post") or "", re.I):
            continue
        phrase = re.sub(r"\s+", " ", text[m.start(): m.end()]).strip()
        phrase = phrase[:120]
        if best is None or n > best[0]:
            best = (n, phrase)
    return (best[0], best[1]) if best else (None, "")


def check_level(title: str, description: str, cfg: dict) -> tuple[bool, list[str], int | None, str, str]:
    """(keep, flags, years_min, years_phrase, reason)."""
    t = clean_title(title)
    bad = has_phrase(t, cfg.get("exclude_levels"))
    if bad:
        return False, [], None, "", f"level excluded ({bad})"
    years, phrase = extract_years(description or "")
    max_years = int(cfg.get("max_years", 3))
    if years is not None and years > max_years:
        return False, [], years, phrase, f"asks {years}+ years"
    flags: list[str] = []
    early = has_phrase(t, cfg.get("early_levels"))
    manager = has_phrase(t, cfg.get("manager_words"))
    if manager and not early and years is None:
        flags.append("years_unknown")
    return True, flags, years, phrase, ""


def experience_label(title: str, years: int | None, cfg: dict) -> str:
    if years is not None:
        return f"{years}+ years"
    if has_phrase(clean_title(title), ["associate", "junior", "jr", "entry", "entry level", "i", "1",
                                       "coordinator", "new grad", "early career"]):
        return "Early career"
    return "Not listed"


# ---- location -------------------------------------------------------------------

US_STATES = {
    "AL": "alabama", "AK": "alaska", "AZ": "arizona", "AR": "arkansas", "CA": "california",
    "CO": "colorado", "CT": "connecticut", "DE": "delaware", "FL": "florida", "GA": "georgia",
    "HI": "hawaii", "ID": "idaho", "IL": "illinois", "IN": "indiana", "IA": "iowa", "KS": "kansas",
    "KY": "kentucky", "LA": "louisiana", "ME": "maine", "MD": "maryland", "MA": "massachusetts",
    "MI": "michigan", "MN": "minnesota", "MS": "mississippi", "MO": "missouri", "MT": "montana",
    "NE": "nebraska", "NV": "nevada", "NH": "new hampshire", "NJ": "new jersey", "NM": "new mexico",
    "NY": "new york", "NC": "north carolina", "ND": "north dakota", "OH": "ohio", "OK": "oklahoma",
    "OR": "oregon", "PA": "pennsylvania", "RI": "rhode island", "SC": "south carolina",
    "SD": "south dakota", "TN": "tennessee", "TX": "texas", "UT": "utah", "VT": "vermont",
    "VA": "virginia", "WA": "washington", "WV": "west virginia", "WI": "wisconsin", "WY": "wyoming",
    "DC": "district of columbia",
}
_STATE_NAME_RE = re.compile(
    r"(?<![a-z])(" + "|".join(sorted((re.escape(v) for v in US_STATES.values()), key=len, reverse=True)) + r")(?![a-z])",
    re.I,
)
_STATE_ABBR_RE = re.compile(r"(?:^|[\s,(/|;-])(" + "|".join(US_STATES) + r")(?=$|[\s,)/|;.-])")


def us_states_in(text: str, abbreviations: bool = True) -> set[str]:
    """US states named in text. Two-letter codes are optional because they
    collide with country codes ("Germany (DE)", "Toronto (CA)")."""
    if not text:
        return set()
    found = set()
    name_to_abbr = {v: k for k, v in US_STATES.items()}
    for m in _STATE_NAME_RE.finditer(text):
        name = m.group(1).lower()
        # "Washington, DC" / "New York City" both still count as their state
        found.add(name_to_abbr[name])
    if abbreviations:
        for m in _STATE_ABBR_RE.finditer(text):      # case-sensitive: "CA", not "ca"
            found.add(m.group(1))
    if re.search(r"\bnyc\b", text, re.I):
        found.add("NY")
    return found


_REMOTE_RE = re.compile(r"(?<![a-z])(remote|work from home|wfh|telecommute|distributed|anywhere)(?![a-z])", re.I)
_NOT_REMOTE_RE = re.compile(r"\b(not remote|no remote|non-remote)\b", re.I)
_HYBRID_RE = re.compile(r"\bhybrid\b", re.I)
_ONSITE_RE = re.compile(r"\b(on-?site|in[- ]office|in[- ]person|office[- ]based)\b", re.I)
_NY_EXCLUDED_RE = re.compile(
    r"(?:(?:cannot|can't|can not|unable to|not able to|do not|don't|will not|won't|are not able to)\s+"
    r"(?:hire|employ|consider|accept|support)[^.]{0,120}\bnew york\b)"
    r"|(?:exclud\w*[^.]{0,80}\bnew york\b)"
    r"|(?:\bnew york\b[^.]{0,40}\b(?:excluded|not eligible|ineligible)\b)",
    re.I,
)
_TITLE_REGION_RE = re.compile(r"\(([^)]*)\)|[-–—,|]\s*([^-–—,|()]+)$")
_DESC_REMOTE_RE = re.compile(r"\b(fully remote|100% remote|remote[- ]first|this (?:is a|role is|position is) (?:fully )?remote|remote (?:role|position|opportunity))\b", re.I)


@dataclass
class LocationDecision:
    keep: bool
    work_mode: str          # Remote / Hybrid / On-site / Unknown
    flags: list[str] = field(default_factory=list)
    reason: str = ""


def decide_location(listing: Listing, cfg: dict) -> LocationDecision:
    loc = (listing.location or "").strip()
    title = listing.title or ""
    desc = listing.description or ""
    text = f"{loc} | {title}"
    stated = (listing.workplace or "").lower()

    is_remote = bool(_REMOTE_RE.search(text)) and not _NOT_REMOTE_RE.search(text)
    is_hybrid = bool(_HYBRID_RE.search(text))
    is_onsite = bool(_ONSITE_RE.search(text))
    if stated == "remote":
        is_remote = True
    elif stated == "hybrid":
        is_hybrid = True
    elif stated == "onsite" and not is_remote and not is_hybrid:
        is_onsite = True
    if listing.remote_board and not is_hybrid and not is_onsite:
        is_remote = True

    mode = "Remote" if is_remote else "Hybrid" if is_hybrid else "On-site" if is_onsite else "Unknown"

    if mode == "Unknown":
        # Read the description for a hint; descriptions are noisy so only strong phrases count.
        if _HYBRID_RE.search(desc):
            mode = "Hybrid"
        elif _DESC_REMOTE_RE.search(desc):
            mode = "Remote"
        elif _ONSITE_RE.search(desc):
            mode = "On-site"

    if mode == "On-site":
        return LocationDecision(False, mode, reason="on-site")

    if mode == "Hybrid":
        if not loc:
            return LocationDecision(True, mode, ["location_unclear"])
        if has_phrase(loc, cfg.get("hybrid_ok_places")):
            return LocationDecision(True, mode)
        return LocationDecision(False, mode, reason=f"hybrid outside NYC metro ({loc[:60]})")

    region_only = False
    if mode == "Unknown":
        if not loc:
            return LocationDecision(True, mode, ["location_unclear"])
        if has_phrase(loc, cfg.get("hybrid_ok_places")):
            return LocationDecision(True, mode, ["work_mode_unclear"])
        if is_region_only(loc):
            # "Texas, United States" with no city: a remote-by-region posting.
            region_only = True
        else:
            # A plain city with no remote/hybrid signal is almost always on-site.
            return LocationDecision(False, mode, reason=f"no remote signal ({loc[:60]})")

    # ---- Remote: must be open to the US and, when states are listed, to New York.
    flags: list[str] = ["work_mode_unclear"] if region_only else []
    region_text = re.sub(_REMOTE_RE, " ", loc)
    extra = listing.extra.get("region") or ""
    if extra:
        region_text = f"{region_text} | {extra}"
    # Regions written into the title: "(Europe)", "- EMEA", ", Canada"
    title_region = " ".join(a or b for a, b in _TITLE_REGION_RE.findall(title))
    non_us = has_phrase(region_text, cfg.get("non_us_regions")) or has_phrase(title_region, cfg.get("non_us_regions"))
    has_canada = bool(re.search(r"\bcanada\b|\bcanadian\b|\(CAD\)", f"{region_text} {title_region}", re.I))
    # With a foreign place named, "DE"/"CA"/"IN" are more likely country codes than states.
    states = us_states_in(region_text, abbreviations=not (non_us or has_canada))
    has_us = bool(has_phrase(region_text, cfg.get("us_words"))) or bool(states)
    if (non_us or has_canada) and not has_us:
        return LocationDecision(False, mode, reason=f"remote outside the US ({(non_us or 'Canada')})")
    if _NY_EXCLUDED_RE.search(desc) or _NY_EXCLUDED_RE.search(loc):
        return LocationDecision(False, mode, reason="remote but excludes New York")
    if states and "NY" not in states:
        if len(states) >= 2 or region_only:
            return LocationDecision(False, mode, reason=f"remote limited to states without NY ({','.join(sorted(states))})")
        flags.append("state_limited_check")
    if not has_us and not states:
        flags.append("region_unclear")
    return LocationDecision(True, "Remote" if region_only else mode, flags)


_COUNTRY_WORDS = re.compile(r"\b(united states(?: of america)?|usa|u\.s\.a?\.?|us|america|north america|remote|anywhere)\b", re.I)


def is_region_only(loc: str) -> bool:
    """True when a location names only US states/countries, no city."""
    rest = _STATE_NAME_RE.sub(" ", loc)
    rest = _STATE_ABBR_RE.sub(" ", rest)
    rest = _COUNTRY_WORDS.sub(" ", rest)
    return not re.sub(r"[\s,;/|()\-]+", "", rest)


# ---- company ----------------------------------------------------------------------

def check_company(listing: Listing, cfg: dict) -> tuple[bool, str]:
    name = clean_company(listing.company).lower()
    if not name or has_phrase(name, cfg.get("unnamed_company_names")) == name or name in (cfg.get("unnamed_company_names") or []):
        return False, "employer not named"
    agency = has_phrase(name, cfg.get("staffing_agencies"))
    if agency and (name == agency or name.startswith(agency)):
        return False, f"staffing agency ({agency})"
    text = f"{listing.title} {listing.description[:800]}"
    phrase = has_phrase(text, cfg.get("unnamed_client_phrases"))
    if phrase:
        return False, f"recruiter post for unnamed client ({phrase})"
    return True, ""


def load_public_companies(path: Path | None = None) -> set[str]:
    p = path or CONFIG_DIR / "public_companies.yml"
    with open(p, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    names = set()
    for item in data.get("companies", []):
        if isinstance(item, dict):
            names.add(clean_company(str(item.get("name", ""))).lower())
            for a in item.get("aliases", []) or []:
                names.add(clean_company(str(a)).lower())
        else:
            names.add(clean_company(str(item)).lower())
    names.discard("")
    return names


def possibly_public(company: str, public: set[str]) -> bool:
    return clean_company(company).lower() in public


def find_tools(text: str, cfg: dict) -> list[str]:
    out = []
    for tool in cfg.get("tools") or []:
        if _phrase_re(str(tool)).search(text or ""):
            out.append(str(tool))
    return out


# ---- date -------------------------------------------------------------------------

def check_date(posted: date | None, today: date, cfg: dict) -> tuple[bool, list[str], str]:
    if posted is None:
        return True, ["no_date"], ""
    age = (today - posted).days
    if age > int(cfg.get("max_age_days", 30)):
        return False, [], f"posted {age} days ago"
    return True, [], ""


# ---- all together ----------------------------------------------------------------

@dataclass
class Decision:
    keep: bool
    reason: str = ""
    role_type: str = ""
    work_mode: str = ""
    flags: list[str] = field(default_factory=list)
    years_min: int | None = None
    years_phrase: str = ""
    experience: str = ""


def prefilter(listing: Listing, cfg: dict) -> bool:
    """Cheap title-only check, used before spending requests on detail pages."""
    role_type, _ = classify_role(listing.title, cfg)
    if not role_type:
        return False
    return not has_phrase(clean_title(listing.title), cfg.get("exclude_levels"))


def evaluate(listing: Listing, cfg: dict, today: date, public: set[str] | None = None) -> Decision:
    role_type, why = classify_role(listing.title, cfg)
    if not role_type:
        return Decision(False, why)
    ok, lflags, years, phrase, why = check_level(listing.title, listing.description, cfg)
    if not ok:
        return Decision(False, why, role_type, years_min=years, years_phrase=phrase)
    ok, dflags, why = check_date(listing.posted, today, cfg)
    if not ok:
        return Decision(False, why, role_type)
    loc = decide_location(listing, cfg)
    if not loc.keep:
        return Decision(False, loc.reason, role_type, loc.work_mode)
    ok, why = check_company(listing, cfg)
    if not ok:
        return Decision(False, why, role_type, loc.work_mode)
    flags = lflags + dflags + loc.flags
    if public and possibly_public(listing.company, public):
        flags.append("possibly_public")
    return Decision(True, "", role_type, loc.work_mode, flags, years, phrase,
                    experience_label(listing.title, years, cfg))
