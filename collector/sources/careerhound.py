"""Career Hound (careerhound.io): scrapes company career pages. There is no
public feed; full search and job links need a sign-in, which we never do. Its
public role pages (e.g. /remote/jobs/customer-success/) show a sample of the
newest roles with title, company, location, pay and first-seen time. We read
those samples; each is flagged board_link_only and the daily scan finds the
employer posting."""
from __future__ import annotations

from selectolax.lexbor import LexborHTMLParser

from . import Context
from ..models import Listing
from ..normalize import parse_date

NAME = "Career Hound"
METHOD = "HTML (public samples)"
KEY = "careerhound"
BASE = "https://www.careerhound.io"


def parse_page(html: str, page_url: str) -> list[Listing]:
    tree = LexborHTMLParser(html)
    out = []
    for row in tree.css("article.job-preview-row"):
        strong = row.css_first("strong")
        if strong is None:
            continue
        meta = row.css_first(".job-preview-copy > span")
        parts = [p.strip() for p in (meta.text(strip=True) if meta else "").split("·")]
        company = parts[0] if parts else ""
        loc = parts[1] if len(parts) > 1 else ""
        mode = parts[2] if len(parts) > 2 else ""
        sal = row.css_first(".job-salary")
        t = row.css_first("time")
        remote = "remote" in mode.lower()
        out.append(Listing(
            source=NAME, company=company, title=strong.text(strip=True), url=page_url,
            location=f"{loc} (remote)" if remote else loc,
            workplace="remote" if remote else "",
            pay=sal.text(strip=True) if sal else "",
            posted=parse_date(t.attributes.get("datetime")) if t else None,
            extra={"region": loc},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out, seen = [], set()
    for page in ctx.settings(KEY).get("pages", ["customer-success"]):
        url = f"{BASE}/remote/jobs/{page}/"
        for l in parse_page(ctx.fetcher.get_text(url), url):
            key = (l.company, l.title)
            if key not in seen:
                seen.add(key)
                out.append(l)
    return out
