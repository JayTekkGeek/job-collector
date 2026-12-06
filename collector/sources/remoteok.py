"""Remote OK (public API): https://remoteok.com/api

Terms: Remote OK asks API users to link back to the Remote OK job URL and name
Remote OK as the source. We keep "Remote OK" in found_on and its job link in
"board_url" on every role it supplied. Data from the API is provided by Remote OK
(https://remoteok.com)."""
from __future__ import annotations

from . import Context, enrich_from_detail
from ..models import Listing
from ..normalize import format_pay, html_to_text, parse_date

NAME = "Remote OK"
METHOD = "API"
KEY = "remoteok"


def collect(ctx: Context) -> list[Listing]:
    data = ctx.fetcher.get_json("https://remoteok.com/api")
    out = []
    for j in data:
        if not isinstance(j, dict) or "position" not in j:
            continue      # first element is the legal notice
        url = j.get("url") or ""
        out.append(Listing(
            source=NAME, company=j.get("company") or "", title=j.get("position") or "",
            url=url, detail_url=url, location=j.get("location") or "",
            description=html_to_text(j.get("description") or ""),
            posted=parse_date(j.get("date") or j.get("epoch")),
            pay=format_pay(j.get("salary_min"), j.get("salary_max"), "USD", "year"),
            remote_board=True, extra={"region": j.get("location") or ""},
        ))
    return out


enrich = enrich_from_detail
