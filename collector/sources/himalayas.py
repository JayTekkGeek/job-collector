"""Himalayas (public jobs API): https://himalayas.app/jobs/api/search?q=...&country=US
Twenty results a page; we read a few pages per search term."""
from __future__ import annotations

from . import Context, enrich_from_detail
from ..models import Listing
from ..normalize import format_pay, html_to_text, parse_date

NAME = "Himalayas"
METHOD = "API"
KEY = "himalayas"


def to_listing(j: dict) -> Listing:
    restr = j.get("locationRestrictions") or []
    loc = ", ".join(restr) if restr else "Anywhere"
    guid = j.get("guid") or (j.get("applicationLink") or "").split("?")[0]
    return Listing(
        source=NAME, company=j.get("companyName") or "", title=j.get("title") or "",
        url=guid, detail_url=guid, location=loc,
        description=html_to_text(j.get("description") or j.get("excerpt") or ""),
        posted=parse_date(j.get("pubDate")),
        pay=format_pay(j.get("minSalary"), j.get("maxSalary"), j.get("currency") or "USD", j.get("salaryPeriod") or ""),
        remote_board=True, extra={"region": loc},
    )


def collect(ctx: Context) -> list[Listing]:
    pages = int(ctx.settings(KEY).get("max_pages", 3))
    out, seen = [], set()
    for term in ctx.search_terms:
        for page in range(1, pages + 1):
            data = ctx.fetcher.get_json("https://himalayas.app/jobs/api/search",
                                        params={"q": term, "country": "US", "sort": "recent", "page": page})
            jobs = data.get("jobs") or []
            for j in jobs:
                l = to_listing(j)
                if l.url and l.url not in seen:
                    seen.add(l.url)
                    out.append(l)
            if len(jobs) < 20:
                break
    return out


enrich = enrich_from_detail
