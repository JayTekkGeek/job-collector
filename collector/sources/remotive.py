"""Remotive: public category pages, e.g. https://remotive.com/remote-jobs/customer-service

Remotive's JSON API (remotive.com/api/remote-jobs) is disallowed for crawlers in
its robots.txt, so we read the public HTML pages instead, which robots.txt
allows. Remotive asks that jobs link back to Remotive: the board link is kept
in found_on and in the url whenever no employer link is found."""
from __future__ import annotations

import re

from selectolax.lexbor import LexborHTMLParser

from . import Context, enrich_from_detail
from ..models import Listing
from ..normalize import parse_relative

NAME = "Remotive"
METHOD = "HTML"
KEY = "remotive"
JOB_URL = re.compile(r"^https://remotive\.com/remote(?:-jobs|/jobs)/[a-z0-9-]+/[a-z0-9-]+-\d+$")


def parse_page(html: str, today) -> list[Listing]:
    tree = LexborHTMLParser(html)
    out = []
    for tile in tree.css("div.job-tile"):
        a = next((x for x in tile.css("a") if JOB_URL.match(x.attributes.get("href") or "")), None)
        if a is None:
            continue
        spans = [s.text(strip=True) for s in a.css("span")]
        spans = [s for s in spans if s and s != "•"]
        title = spans[0] if spans else a.text(strip=True)
        company = spans[1] if len(spans) > 1 else ""
        loc_div = tile.css_first("div.tag-small")
        sal = tile.css_first(".job-tile-salary-text")
        age = tile.css_first("span.tw-text-xs")
        url = a.attributes["href"]
        out.append(Listing(
            source=NAME, company=company, title=title, url=url, detail_url=url,
            location=loc_div.text(strip=True) if loc_div else "",
            pay=sal.text(strip=True) if sal else "",
            posted=parse_relative(age.text(strip=True), today) if age else None,
            remote_board=True,
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out, seen = [], set()
    for cat in ctx.settings(KEY).get("categories", ["customer-service"]):
        html = ctx.fetcher.get_text(f"https://remotive.com/remote-jobs/{cat}")
        for l in parse_page(html, ctx.today):
            if l.url not in seen:
                seen.add(l.url)
                out.append(l)
    return out


enrich = enrich_from_detail
