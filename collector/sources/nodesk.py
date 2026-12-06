"""NoDesk (nodesk.co): server-rendered category pages, e.g. /remote-jobs/customer-success/.
Each job card has title, company, location and a <time datetime>. Matching jobs
are opened to read their JSON-LD and find the employer's apply link."""
from __future__ import annotations

from selectolax.lexbor import LexborHTMLParser

from . import Context, enrich_from_detail
from ..models import Listing
from ..normalize import parse_date

NAME = "NoDesk"
METHOD = "HTML"
KEY = "nodesk"
BASE = "https://nodesk.co"


def parse_page(html: str) -> list[Listing]:
    tree = LexborHTMLParser(html)
    out = []
    for h2 in tree.css("h2"):
        a = h2.css_first("a")
        href = (a.attributes.get("href") or "") if a else ""
        if not href.startswith("/remote-jobs/") or href.count("/") != 3:
            continue
        card = h2.parent
        while card is not None and card.tag != "li":
            card = card.parent
        if card is None:
            continue
        h3 = card.css_first("h3")
        if h3 is None or not h3.text(strip=True):
            continue                      # category navigation, not a job card
        h5 = card.css_first("h5")
        t = card.css_first("time")
        url = BASE + href
        out.append(Listing(
            source=NAME,
            company=h3.text(strip=True) if h3 else "",
            title=a.text(strip=True),
            url=url,
            detail_url=url,
            location=h5.text(strip=True) if h5 else "",
            posted=parse_date((t.attributes.get("datetime") or "")) if t else None,
            remote_board=True,
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out, seen = [], set()
    for cat in ctx.settings(KEY).get("categories", ["customer-success"]):
        html = ctx.fetcher.get_text(f"{BASE}/remote-jobs/{cat}/")
        for l in parse_page(html):
            if l.url not in seen:
                seen.add(l.url)
                out.append(l)
    return out


enrich = enrich_from_detail
