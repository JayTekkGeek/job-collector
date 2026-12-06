"""YC jobs (ycombinator.com/jobs): public role pages carry the job list as JSON in
the page's data-page attribute. Ages are relative ("5 days"), so dates are
approximate. Applying goes through Work at a Startup, so the url stays the YC
job page (flag board_link_only)."""
from __future__ import annotations

import html as htmllib
import json
import re

from . import Context
from ..http import FetchError
from ..models import Listing
from ..normalize import parse_relative

NAME = "YC Jobs"
METHOD = "HTML (embedded JSON)"
KEY = "ycombinator"
BASE = "https://www.ycombinator.com"


def parse_page(html: str, today) -> list[Listing]:
    m = re.search(r'data-page="([^"]*)"', html)
    if not m:
        raise FetchError("YC page has no data-page JSON")
    props = json.loads(htmllib.unescape(m.group(1))).get("props", {})
    out = []
    for j in props.get("jobPostings") or []:
        url = BASE + (j.get("url") or "")
        loc = j.get("location") or ""
        exp = j.get("minExperience") or ""
        desc = f"{j.get('companyOneLiner') or ''}. Minimum experience: {exp}. {j.get('visa') or ''}"
        out.append(Listing(
            source=NAME, company=j.get("companyName") or "", title=j.get("title") or "",
            url=url, location=loc, description=desc,
            posted=parse_relative(j.get("createdAt") or "", today),
            pay=j.get("salaryRange") or "",
            workplace="remote" if re.search(r"\bremote\b", loc, re.I) else "",
            extra={"batch": j.get("companyBatchName"), "min_experience": exp},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out, seen = [], set()
    for role in ctx.settings(KEY).get("roles", ["sales-manager"]):
        for suffix in ("", "/remote"):
            try:
                html = ctx.fetcher.get_text(f"{BASE}/jobs/role/{role}{suffix}")
            except FetchError:
                if suffix:
                    continue
                raise
            for l in parse_page(html, ctx.today):
                if l.url not in seen:
                    seen.add(l.url)
                    out.append(l)
    return out
