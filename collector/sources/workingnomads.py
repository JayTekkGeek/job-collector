"""Working Nomads (public API): https://www.workingnomads.com/api/exposed_jobs/
Returns the newest few dozen remote jobs."""
from __future__ import annotations

from . import Context
from ..models import Listing
from ..normalize import find_pay, html_to_text, parse_date

NAME = "Working Nomads"
METHOD = "API"
KEY = "workingnomads"


def collect(ctx: Context) -> list[Listing]:
    data = ctx.fetcher.get_json("https://www.workingnomads.com/api/exposed_jobs/")
    out = []
    for j in data:
        desc = html_to_text(j.get("description") or "")
        out.append(Listing(
            source=NAME, company=j.get("company_name") or "", title=j.get("title") or "",
            url=j.get("url") or "", location=j.get("location") or "", description=desc,
            posted=parse_date(j.get("pub_date")), pay=find_pay(desc), remote_board=True,
            extra={"region": j.get("location") or ""},
        ))
    return out
