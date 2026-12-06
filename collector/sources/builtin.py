"""Built In (builtin.com, including Built In NYC): server-rendered search pages
with job cards (company, title, work mode, location, pay, level, age).
Matching jobs are opened to read their JSON-LD (date, description)."""
from __future__ import annotations

from selectolax.lexbor import LexborHTMLParser

from . import Context, enrich_from_detail
from ..models import Listing
from ..normalize import parse_relative

NAME = "Built In"
METHOD = "HTML"
KEY = "builtin"
BASE = "https://builtin.com"


def parse_page(html: str, today) -> list[Listing]:
    tree = LexborHTMLParser(html)
    out = []
    for card in tree.css('[data-id="job-card"]'):
        t = card.css_first('[data-id="job-card-title"]')
        c = card.css_first('[data-id="company-title"]')
        if t is None:
            continue
        attrs = [s.text(strip=True) for s in card.css(".bounded-attribute-section span.font-barlow")]
        mode = attrs[0] if attrs else ""
        loc = attrs[1] if len(attrs) > 1 else ""
        pay = next((a for a in attrs if "Annually" in a or "Hourly" in a or "K" in a and "-" in a), "")
        age = card.css_first("span.fs-xs")
        url = BASE + (t.attributes.get("href") or "")
        workplace = ""
        ml = mode.lower()
        if "remote" in ml:
            workplace = "remote"
        elif "hybrid" in ml:
            workplace = "hybrid"
        elif "office" in ml:
            workplace = "onsite"
        out.append(Listing(
            source=NAME, company=c.text(strip=True) if c else "", title=t.text(strip=True),
            url=url, detail_url=url, location=f"{loc} ({mode})" if mode else loc, workplace=workplace,
            pay=pay.replace(" Annually", "/yr").replace(" Hourly", "/hr"),
            posted=parse_relative(age.text(strip=True), today) if age else None,
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    s = ctx.settings(KEY)
    out, seen = [], set()
    for path in s.get("pages", ["/jobs/remote/customer-success"]):
        for page in range(1, int(s.get("max_pages", 2)) + 1):
            url = BASE + path
            params = {"page": page} if page > 1 else None
            html = ctx.fetcher.get_text(url, params=params)
            jobs = parse_page(html, ctx.today)
            for l in jobs:
                if l.url not in seen:
                    seen.add(l.url)
                    out.append(l)
            if len(jobs) < 20:
                break
    return out


enrich = enrich_from_detail
