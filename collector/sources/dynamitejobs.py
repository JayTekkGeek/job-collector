"""Dynamite Jobs: its job lists are drawn in the browser by JavaScript from a
search service; the HTML pages carry no listings and robots.txt disallows its
/api/ paths. Per the build rules (no workarounds) this source is skipped and
logged. Dynamite Jobs postings usually also appear on the employer's own
board or on We Work Remotely, which the collector reads.

If Dynamite Jobs ever serves listings in plain HTML or RSS, add parsing here."""
from __future__ import annotations

import re

from . import Context
from ..http import Skipped
from ..models import Listing

NAME = "Dynamite Jobs"
METHOD = "HTML (needs JavaScript)"
KEY = "dynamitejobs"


def collect(ctx: Context) -> list[Listing]:
    html = ctx.fetcher.get_text("https://dynamitejobs.com/remote-customer-success-jobs")
    links = set(re.findall(r'href="(/company/[^"]+/remote-job/[^"]+)"', html))
    if not links:
        raise Skipped("job list is drawn by JavaScript; no listings in the HTML (skipped by design)")
    return [Listing(source=NAME, company=l.split("/")[2].replace("-", " ").title(),
                    title=l.rsplit("/", 1)[-1].replace("-", " ").title(),
                    url="https://dynamitejobs.com" + l, detail_url="https://dynamitejobs.com" + l,
                    remote_board=True) for l in sorted(links)]
