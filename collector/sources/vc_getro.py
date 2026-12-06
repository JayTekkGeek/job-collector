"""VC portfolio job boards that run on Getro (Accel, General Catalyst, Insight
Partners, ...). Getro's own API host (api.getro.com) disallows crawlers in its
robots.txt, so we read each fund's public board page instead
(https://jobs.<fund>.com/jobs?q=<term>), whose __NEXT_DATA__ carries the first
20 results for each search term, with the employer's own posting URL."""
from __future__ import annotations

import json
import re

from . import Context
from ..http import Blocked, FetchError
from ..models import Listing
from ..normalize import format_pay, parse_date

NAME = "VC boards (Getro)"
METHOD = "HTML (embedded JSON)"
KEY = "vc_getro"
_NEXT = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
_MODE = {"remote": "remote", "hybrid": "hybrid", "on_site": "onsite"}


def parse_page(html: str, board_url: str, fund: str) -> list[Listing]:
    m = _NEXT.search(html)
    if not m:
        raise FetchError(f"{fund} board has no __NEXT_DATA__")
    state = json.loads(m.group(1))["props"]["pageProps"].get("initialState") or {}
    out = []
    for j in (state.get("jobs") or {}).get("found") or []:
        org = j.get("organization") or {}
        locs = j.get("locations") or j.get("searchableLocations") or []
        board_link = f"{board_url}/companies/{org.get('slug', '')}/jobs/{j.get('slug', '')}"
        lo, hi = j.get("compensationAmountMinCents"), j.get("compensationAmountMaxCents")
        pay = ""
        if j.get("compensationPublic") and (lo or hi):
            pay = format_pay((lo or 0) / 100, (hi or 0) / 100, j.get("compensationCurrency") or "USD",
                             j.get("compensationPeriod") or "")
        out.append(Listing(
            source=NAME, company=org.get("name") or "", title=j.get("title") or "",
            url=j.get("url") or board_link, employer_url=j.get("url") or "",
            location="; ".join(locs), workplace=_MODE.get(j.get("workMode") or "", ""),
            posted=parse_date(j.get("createdAt")), pay=pay,
            extra={"fund": fund, "board_url": board_link, "stage": org.get("stage")},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out, seen, ok, errors = [], set(), 0, []
    for b in ctx.settings(KEY).get("boards", []):
        try:
            for term in ctx.search_terms:
                html = ctx.fetcher.get_text(f"{b['url']}/jobs", params={"q": term})
                for l in parse_page(html, b["url"], b["name"]):
                    key = l.employer_url or l.extra["board_url"]
                    if key not in seen:
                        seen.add(key)
                        out.append(l)
            ok += 1
        except (Blocked, FetchError) as e:
            ctx.board_error(KEY, b["name"], e)
            errors.append(b["name"])
    if not ok:
        raise FetchError(f"all Getro boards failed: {', '.join(errors)}")
    ctx.note(KEY, f"{ok} fund boards read" + (f"; failed: {', '.join(errors)}" if errors else ""))
    return out
