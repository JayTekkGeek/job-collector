"""Jobspresso: category pages list the latest jobs as
"<a>Title</a> at Company (Region) <time datetime=...>".

Its RSS feed (/?feed=job_feed) is disallowed by robots.txt ("Disallow: /*?"),
so we read the category pages instead and open matching jobs for the
employer's apply link."""
from __future__ import annotations

import re

from selectolax.lexbor import LexborHTMLParser

from . import Context, enrich_from_detail
from ..models import Listing
from ..normalize import parse_date

NAME = "Jobspresso"
METHOD = "HTML"
KEY = "jobspresso"
_TAIL = re.compile(r"^\s*at\s+(?P<company>.+?)(?:\s+\((?P<region>[^)]*)\))?\s*$", re.S)


def parse_page(html: str) -> list[Listing]:
    tree = LexborHTMLParser(html)
    out = []
    for li in tree.css("div.jp-crawl-jobs li"):
        a = li.css_first("a")
        if a is None:
            continue
        href = a.attributes.get("href") or ""
        if "/job/" not in href:
            continue
        t = li.css_first("time")
        tail = li.text(separator=" ")
        title = a.text(strip=True)
        tail = tail.replace(title, "", 1)
        if t is not None:
            tail = tail.replace(t.text(), "")
        m = _TAIL.match(tail)
        company = m.group("company").strip() if m else ""
        region = (m.group("region") or "") if m else ""
        out.append(Listing(
            source=NAME, company=company, title=title, url=href, detail_url=href,
            location=region, posted=parse_date(t.attributes.get("datetime")) if t else None,
            remote_board=True, extra={"region": region},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out, seen = [], set()
    for page in ctx.settings(KEY).get("pages", ["remote-customer-service-jobs"]):
        html = ctx.fetcher.get_text(f"https://jobspresso.co/{page}/")
        for l in parse_page(html):
            if l.url not in seen:
                seen.add(l.url)
                out.append(l)
    return out


enrich = enrich_from_detail
