"""One module per source. Each exposes NAME, METHOD and collect(ctx) -> list[Listing].

A source may raise http.Blocked or http.FetchError; the runner records it in
coverage.json and carries on with the other sources."""
from __future__ import annotations

import importlib
import json
import re
from dataclasses import dataclass, field
from datetime import date

from ..http import Fetcher
from ..models import Listing
from ..normalize import detect_ats, html_to_text, parse_date

MODULES = [
    # company ATS boards
    "greenhouse", "lever", "ashby", "workable", "smartrecruiters", "rippling", "breezy", "personio",
    # job boards
    "careerhound", "nodesk", "wellfound", "weworkremotely", "remotive", "himalayas", "remoteok",
    "workingnomads", "jobspresso", "dynamitejobs", "justremote", "remoteco", "remoterocketship",
    "builtin", "ycombinator",
    # VC portfolio boards
    "vc_getro", "vc_a16z", "vc_consider",
]


def load_all():
    return [importlib.import_module(f"{__name__}.{m}") for m in MODULES]


@dataclass
class Context:
    fetcher: Fetcher
    filters: dict
    sources_cfg: dict
    companies: list[dict]           # from config/companies.yml + discovered
    today: date
    notes: dict = field(default_factory=dict)       # source key -> list of notes
    board_errors: dict = field(default_factory=dict)  # source key -> {board: error}
    deadline: float = 0.0                           # time.monotonic() after which to wrap up

    def out_of_time(self) -> bool:
        import time
        return bool(self.deadline) and time.monotonic() > self.deadline

    def settings(self, key: str) -> dict:
        return (self.sources_cfg.get("sources") or {}).get(key) or {}

    @property
    def search_terms(self) -> list[str]:
        return self.sources_cfg.get("search_terms") or ["customer success", "account manager"]

    def companies_for(self, ats: str) -> list[dict]:
        return [c for c in self.companies if c.get("ats") == ats and c.get("enabled", True) is not False]

    def note(self, key: str, msg: str) -> None:
        self.notes.setdefault(key, []).append(msg)

    def board_error(self, key: str, board: str, err: Exception) -> None:
        self.board_errors.setdefault(key, {})[board] = f"{type(err).__name__}: {err}"[:200]


# ---- helpers shared by several sources --------------------------------------------

def json_ld_blocks(html: str) -> list:
    out = []
    for m in re.finditer(r'<script[^>]*type=["\']?application/ld\+json["\']?[^>]*>(.*?)</script>', html, re.S | re.I):
        raw = m.group(1).strip()
        try:
            data = json.loads(raw)
        except ValueError:
            try:
                data = json.loads(re.sub(r"[\x00-\x1f]", " ", raw))
            except ValueError:
                continue
        items = data if isinstance(data, list) else [data]
        for it in items:
            if isinstance(it, dict) and "@graph" in it:
                out.extend(x for x in it["@graph"] if isinstance(x, dict))
            elif isinstance(it, dict):
                out.append(it)
    return out


def job_posting_ld(html: str) -> dict | None:
    for b in json_ld_blocks(html):
        t = b.get("@type")
        if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
            return b
    return None


def ld_location(jp: dict) -> tuple[str, bool]:
    """(location text, is_remote) from a JobPosting."""
    parts = []
    remote = str(jp.get("jobLocationType", "")).upper() == "TELECOMMUTE"
    locs = jp.get("jobLocation") or []
    for loc in locs if isinstance(locs, list) else [locs]:
        if not isinstance(loc, dict):
            continue
        addr = loc.get("address") or {}
        if isinstance(addr, dict):
            bits = [addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")]
            bits = [b.get("name") if isinstance(b, dict) else b for b in bits]
            s = ", ".join(str(b) for b in bits if b)
            if s:
                parts.append(s)
    reqs = jp.get("applicantLocationRequirements") or []
    for r in reqs if isinstance(reqs, list) else [reqs]:
        if isinstance(r, dict) and r.get("name"):
            parts.append(str(r["name"]))
    text = "; ".join(dict.fromkeys(parts))
    if remote:
        text = ("Remote" + (f" ({text})" if text else "")).strip()
    return text, remote


def ld_pay(jp: dict) -> str:
    from ..normalize import format_pay
    bs = jp.get("baseSalary")
    if not isinstance(bs, dict):
        return ""
    val = bs.get("value") or {}
    if isinstance(val, dict):
        return format_pay(val.get("minValue") or val.get("value"), val.get("maxValue"),
                          bs.get("currency") or "USD", str(val.get("unitText", "")).lower())
    return format_pay(val, None, bs.get("currency") or "USD")


ATS_HOST_RE = re.compile(
    r"https?://(?:job-boards(?:\.eu)?\.greenhouse\.io|boards\.greenhouse\.io|jobs(?:\.eu)?\.lever\.co|jobs\.ashbyhq\.com|"
    r"apply\.workable\.com|jobs\.smartrecruiters\.com|ats\.rippling\.com|[a-z0-9-]+\.breezy\.hr|[a-z0-9-]+\.jobs\.personio\.(?:de|com))"
    r"[^\s\"'<>)\\]*",
    re.I,
)


def find_employer_link(html: str) -> str:
    """First link to a known ATS posting found in a page."""
    best = ""
    for m in ATS_HOST_RE.finditer(html or ""):
        url = m.group(0).rstrip(".,;")
        info = detect_ats(url)
        if info and info[2]:
            return url.split("?")[0] if "greenhouse" not in url else url.split("&")[0]
        if info and not best:
            best = url
    return best


def enrich_from_detail(ctx: Context, listing: Listing) -> None:
    """Open the board's own job page and fill in what the list page lacked:
    employer link, date, location, description (JSON-LD when present)."""
    if not listing.detail_url:
        return
    html = ctx.fetcher.get_text(listing.detail_url)
    jp = job_posting_ld(html)
    if jp:
        if not listing.posted:
            listing.posted = parse_date(jp.get("datePosted"))
        org = jp.get("hiringOrganization")
        if isinstance(org, dict) and org.get("name") and not listing.company:
            listing.company = str(org["name"])
        loc, remote = ld_location(jp)
        if loc and (not listing.location or listing.location.lower() in ("remote", "anywhere")):
            listing.location = loc if not listing.location else f"{listing.location}; {loc}"
        if remote and not listing.workplace:
            listing.workplace = "remote"
        if jp.get("description") and len(listing.description) < 400:
            listing.description = html_to_text(str(jp["description"]))
        if not listing.pay:
            listing.pay = ld_pay(jp)
        for key in ("url", "sameAs"):
            v = jp.get(key)
            if isinstance(v, str) and detect_ats(v):
                listing.employer_url = listing.employer_url or v
    link = find_employer_link(html)
    if link and not listing.employer_url:
        listing.employer_url = link
    if not listing.description:
        listing.description = html_to_text(html)[:4000]
