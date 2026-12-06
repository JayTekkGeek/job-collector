"""JustRemote: category pages embed their job list as JSON in
window.__PRELOADED_STATE__ (jobsState.entity.all)."""
from __future__ import annotations

import json
from datetime import date

from . import Context, enrich_from_detail
from ..http import FetchError
from ..models import Listing

NAME = "JustRemote"
METHOD = "HTML (embedded JSON)"
KEY = "justremote"
MARK = "window.__PRELOADED_STATE__ = "
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _date(s: str, today: date) -> date | None:
    """'06 Dec' -> most recent such date not in the future."""
    try:
        day, mon = s.split()[:2]
        d = date(today.year, MONTHS[mon[:3].lower()], int(day))
    except (ValueError, KeyError, IndexError):
        return None
    if d > today:
        d = d.replace(year=today.year - 1)
    return d


def parse_page(html: str, today: date) -> list[Listing]:
    i = html.find(MARK)
    if i < 0:
        raise FetchError("JustRemote page has no embedded job data")
    state, _ = json.JSONDecoder().raw_decode(html[i + len(MARK):])
    jobs = (((state.get("jobsState") or {}).get("entity") or {}).get("all")) or []
    out = []
    for j in jobs:
        if j.get("is_active") is False:
            continue
        url = "https://justremote.co/" + (j.get("href") or "").lstrip("/")
        restr = j.get("location_restrictions") or []
        loc = ", ".join(restr) if restr else (j.get("job_country") or "")
        rt = (j.get("remote_type") or "").lower()
        out.append(Listing(
            source=NAME, company=j.get("company_name") or "", title=j.get("title") or "",
            url=url, detail_url=url, location=loc or "Remote",
            posted=_date(j.get("date") or "", today), remote_board=True,
            workplace="remote" if "remote" in rt else "",
            extra={"region": loc},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out, seen = [], set()
    for page in ctx.settings(KEY).get("pages", ["remote-customer-service-jobs"]):
        html = ctx.fetcher.get_text(f"https://justremote.co/{page}")
        for l in parse_page(html, ctx.today):
            if l.url not in seen:
                seen.add(l.url)
                out.append(l)
    return out


enrich = enrich_from_detail
