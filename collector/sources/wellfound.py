"""Wellfound (formerly AngelList Talent): public role pages such as
https://wellfound.com/role/r/customer-success-manager

As of 2026-12-06 Wellfound redirects automated visitors away from role pages
(HTTP 303 to /remote) and serves its listings only to signed-in browsers, so
this source normally skips cleanly. If the role page ever loads, its embedded
__NEXT_DATA__ / JSON-LD job data is parsed."""
from __future__ import annotations

import json
import re

from . import Context, json_ld_blocks, ld_location
from ..http import Blocked
from ..models import Listing
from ..normalize import html_to_text, parse_date

NAME = "Wellfound"
METHOD = "HTML"
KEY = "wellfound"


def parse_page(html: str) -> list[Listing]:
    out = []
    for b in json_ld_blocks(html):
        if b.get("@type") == "JobPosting" and b.get("title"):
            org = b.get("hiringOrganization") or {}
            loc, remote = ld_location(b)
            out.append(Listing(source=NAME, company=org.get("name", "") if isinstance(org, dict) else "",
                               title=b["title"], url=b.get("url") or "", detail_url=b.get("url") or "",
                               location=loc, workplace="remote" if remote else "",
                               posted=parse_date(b.get("datePosted")),
                               description=html_to_text(b.get("description") or "")))
    if out:
        return out
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return out
    data = json.loads(m.group(1))

    def walk(o):
        if isinstance(o, dict):
            if o.get("__typename") == "JobListingSearchResult" or ("title" in o and "slug" in o and "remote" in o):
                yield o
            for v in o.values():
                yield from walk(v)
        elif isinstance(o, list):
            for v in o:
                yield from walk(v)

    for j in walk(data):
        url = f"https://wellfound.com/jobs/{j.get('id')}-{j.get('slug')}"
        locs = j.get("locationNames") or []
        out.append(Listing(source=NAME, company=(j.get("startup") or {}).get("name", "") if isinstance(j.get("startup"), dict) else "",
                           title=j.get("title") or "", url=url, detail_url=url,
                           location=", ".join(locs) if isinstance(locs, list) else str(locs),
                           workplace="remote" if j.get("remote") else "",
                           posted=parse_date(j.get("liveStartAt"))))
    return out


def collect(ctx: Context) -> list[Listing]:
    out = []
    for role in ctx.settings(KEY).get("roles", ["customer-success-manager"]):
        url = f"https://wellfound.com/role/r/{role}"
        r = ctx.fetcher.get(url)
        if "/role/" not in str(r.url):
            raise Blocked(f"redirected to {r.url} (role pages not served to bots)")
        out.extend(parse_page(r.text))
    return out
