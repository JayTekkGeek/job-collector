"""Remote.co: category pages such as https://remote.co/remote-jobs/customer-service/

As of 2026-12-06 remote.co does not answer requests from non-browser clients
(connections time out), so this source normally fails soft and is logged in
coverage.json. The parser below reads JSON-LD job data or job links if the
site starts answering again."""
from __future__ import annotations

import re

from selectolax.lexbor import LexborHTMLParser

from . import Context, enrich_from_detail, json_ld_blocks, ld_location
from ..models import Listing
from ..normalize import html_to_text, parse_date

NAME = "Remote.co"
METHOD = "HTML"
KEY = "remoteco"
BASE = "https://remote.co"


def parse_page(html: str) -> list[Listing]:
    out = []
    for b in json_ld_blocks(html):
        items = []
        if b.get("@type") == "ItemList":
            items = [i.get("item") or i for i in b.get("itemListElement") or [] if isinstance(i, dict)]
        elif b.get("@type") == "JobPosting":
            items = [b]
        for jp in items:
            if not isinstance(jp, dict) or not jp.get("title"):
                continue
            org = jp.get("hiringOrganization") or {}
            loc, _ = ld_location(jp)
            url = jp.get("url") or ""
            out.append(Listing(source=NAME, company=org.get("name", "") if isinstance(org, dict) else "",
                               title=jp["title"], url=url, detail_url=url, location=loc or "Remote",
                               posted=parse_date(jp.get("datePosted")),
                               description=html_to_text(jp.get("description") or ""), remote_board=True))
    if out:
        return out
    tree = LexborHTMLParser(html)
    for a in tree.css("a"):
        href = a.attributes.get("href") or ""
        if re.search(r"/job(?:-details)?/[a-z0-9-]+", href) and a.text(strip=True):
            url = href if href.startswith("http") else BASE + href
            out.append(Listing(source=NAME, company="", title=a.text(strip=True), url=url,
                               detail_url=url, remote_board=True))
    return out


def collect(ctx: Context) -> list[Listing]:
    out, seen = [], set()
    for page in ctx.settings(KEY).get("pages", ["customer-service"]):
        html = ctx.fetcher.get_text(f"{BASE}/remote-jobs/{page}/")
        for l in parse_page(html):
            if l.url not in seen:
                seen.add(l.url)
                out.append(l)
    return out


enrich = enrich_from_detail
