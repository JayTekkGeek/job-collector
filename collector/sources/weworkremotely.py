"""We Work Remotely: category RSS feeds, e.g.
https://weworkremotely.com/categories/remote-customer-support-jobs.rss
Titles are "Company: Title"; the region field says where the job hires."""
from __future__ import annotations

import re

import feedparser

from . import Context, enrich_from_detail, find_employer_link
from ..models import Listing
from ..normalize import find_pay, html_to_text, parse_date

NAME = "We Work Remotely"
METHOD = "RSS"
KEY = "weworkremotely"


def parse_feed(xml: str) -> list[Listing]:
    feed = feedparser.parse(xml)
    out = []
    for e in feed.entries:
        raw = e.get("title", "")
        company, _, title = raw.partition(":")
        if not title:
            company, title = "", raw
        link = (e.get("id") or e.get("link") or "").split("?")[0]
        summary = e.get("summary", "")
        desc = html_to_text(summary)
        region = ", ".join(x for x in (e.get("region"), e.get("country"), e.get("state")) if x)
        employer = find_employer_link(summary)
        out.append(Listing(
            source=NAME, company=company.strip(), title=title.strip(), url=link, detail_url=link,
            location=region, description=desc, posted=parse_date(e.get("published")),
            pay=find_pay(desc), employer_url=employer, remote_board=True,
            extra={"region": region},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out, seen = [], set()
    for feed in ctx.settings(KEY).get("feeds", ["remote-customer-support-jobs"]):
        xml = ctx.fetcher.get_text(f"https://weworkremotely.com/categories/{feed}.rss")
        for l in parse_feed(xml):
            if l.url not in seen:
                seen.add(l.url)
                out.append(l)
    return out


def enrich(ctx: Context, listing: Listing) -> None:
    """The job page links out to the employer's application ("Apply for this position")."""
    html = ctx.fetcher.get_text(listing.detail_url)
    link = find_employer_link(html)
    if not link:
        m = re.search(r'<a[^>]+href="(https?://(?!weworkremotely\.com)[^"]+)"[^>]*>\s*(?:<[^>]+>\s*)*Apply', html, re.I)
        link = m.group(1) if m else ""
    if link:
        listing.employer_url = link
    if not listing.posted:
        enrich_from_detail(ctx, listing)
