"""a16z portfolio jobs (jobs.a16z.com). The page is a Next.js app whose
server-rendered payload (self.__next_f) includes the first 25 job objects for
a search (?q=<term>), each with the employer's apply URL."""
from __future__ import annotations

import json
import re

from . import Context
from ..http import FetchError
from ..models import Listing
from ..normalize import format_pay, html_to_text, parse_date

NAME = "VC boards (a16z)"
METHOD = "HTML (embedded JSON)"
KEY = "vc_a16z"
BASE = "https://jobs.a16z.com"
_PUSH = re.compile(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', re.S)


def _payload(html: str) -> str:
    parts = []
    for c in _PUSH.findall(html):
        try:
            parts.append(json.loads('"' + c + '"'))
        except ValueError:
            continue
    return "".join(parts)


def parse_page(html: str) -> list[Listing]:
    txt = _payload(html)
    if not txt:
        raise FetchError("a16z page has no embedded data")
    dec = json.JSONDecoder()
    out, seen = [], set()
    for m in re.finditer(r'"external_id":"', txt):
        start = txt.rfind('{"id":', 0, m.start())
        if start < 0 or start in seen:
            continue
        seen.add(start)
        try:
            j, _ = dec.raw_decode(txt[start:])
        except ValueError:
            continue
        if not isinstance(j, dict) or not j.get("title") or j.get("active") is False:
            continue
        hybrid, remote = j.get("hybrid"), j.get("remote")
        pay = j.get("compensation_summary") or format_pay(j.get("salary_min"), j.get("salary_max"),
                                                          j.get("salary_currency") or "USD", j.get("salary_period") or "")
        url = j.get("apply_url") or j.get("url") or ""
        out.append(Listing(
            source=NAME, company=j.get("company_name") or "", title=j["title"].strip(), url=url,
            employer_url=j.get("apply_url") or "", location=j.get("location") or "",
            workplace="remote" if remote else "hybrid" if hybrid else "",
            description=html_to_text(j.get("description_html") or ""),
            posted=parse_date(j.get("posted_at")), pay=pay,
            extra={"fund": "a16z", "stage": j.get("company_stage")},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out, seen = [], set()
    for term in ctx.search_terms:
        html = ctx.fetcher.get_text(f"{BASE}/jobs", params={"q": term})
        for l in parse_page(html):
            key = l.url or (l.company, l.title)
            if key not in seen:
                seen.add(key)
                out.append(l)
    return out
