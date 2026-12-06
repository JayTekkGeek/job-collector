"""Remote Rocketship: search pages carry their results as JSON in __NEXT_DATA__,
including the employer's own posting URL, seniority and US-state limits.
https://www.remoterocketship.com/remote-jobs/?jobTitle=...&locations=United+States&page=N"""
from __future__ import annotations

import json
import re

from . import Context
from ..http import FetchError
from ..models import Listing
from ..normalize import parse_date

NAME = "Remote Rocketship"
METHOD = "HTML (embedded JSON)"
KEY = "remoterocketship"
_NEXT = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def parse_page(html: str) -> tuple[list[Listing], int]:
    m = _NEXT.search(html)
    if not m:
        raise FetchError("Remote Rocketship page has no __NEXT_DATA__")
    pp = json.loads(m.group(1))["props"]["pageProps"]
    out = []
    for j in pp.get("initialJobOpenings") or []:
        if j.get("dateDeleted"):
            continue
        comp = j.get("company") or {}
        board = f"https://www.remoterocketship.com/publicjobs/company/{comp.get('slug', '')}/jobs/{j.get('slug', '')}/"
        loc = j.get("location") or ""
        states = j.get("locationUSStates") or []
        if states:
            loc = f"{loc} ({', '.join(states)})"
        sal = (j.get("salaryRange") or {}).get("salaryHumanReadableText") or ""
        lt = (j.get("locationType") or "").lower()
        desc = " ".join(x for x in (j.get("jobDescriptionSummary"), j.get("twoLineJobDescriptionSummary")) if x)
        employer = j.get("url") or ""
        out.append(Listing(
            source=NAME, company=comp.get("name") or "", title=j.get("roleTitle") or "",
            url=employer or board, employer_url=employer, detail_url=board, location=loc,
            workplace={"remote": "remote", "hybrid": "hybrid", "onsite": "onsite", "on-site": "onsite"}.get(lt, ""),
            description=desc, posted=parse_date(j.get("created_at")), pay=sal,
            extra={"region": loc, "board_url": board, "is_senior": bool(j.get("isSenior") or j.get("isLead"))},
        ))
    return out, int(pp.get("initialTotalJobCount") or 0)


def collect(ctx: Context) -> list[Listing]:
    s = ctx.settings(KEY)
    max_pages = int(s.get("max_pages", 3))
    out, seen = [], set()
    for title in s.get("job_titles", ["Customer Success Manager"]):
        for page in range(1, max_pages + 1):
            html = ctx.fetcher.get_text("https://www.remoterocketship.com/remote-jobs/",
                                        params={"jobTitle": title, "locations": "United States", "page": page})
            jobs, total = parse_page(html)
            for l in jobs:
                key = l.employer_url or l.detail_url
                if key not in seen:
                    seen.add(key)
                    out.append(l)
            if not jobs or page * 20 >= total:
                break
    return out
