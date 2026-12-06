"""Workable boards (public widget API):
https://apply.workable.com/api/v1/widget/accounts/<token>?details=true"""
from __future__ import annotations

from . import Context
from ..http import Blocked, FetchError
from ..models import Listing
from ..normalize import find_pay, html_to_text, parse_date

NAME = "Workable"
METHOD = "API"
KEY = "workable"


def board(ctx: Context, token: str, fallback_name: str = "") -> list[Listing]:
    data = ctx.fetcher.get_json(f"https://apply.workable.com/api/v1/widget/accounts/{token}",
                                params={"details": "true"})
    company = data.get("name") or fallback_name or token
    out = []
    for j in data.get("jobs", []):
        locs = []
        for l in j.get("locations") or []:
            locs.append(", ".join(x for x in (l.get("city"), l.get("region"), l.get("country")) if x))
        if not locs:
            locs.append(", ".join(x for x in (j.get("city"), j.get("state"), j.get("country")) if x))
        loc = "; ".join(dict.fromkeys(l for l in locs if l))
        desc = html_to_text(j.get("description") or "")
        url = j.get("url") or j.get("shortlink") or ""
        out.append(Listing(
            source=NAME, company=company, title=j.get("title") or "", url=url, employer_url=url,
            ats="workable", location=loc,
            workplace="remote" if str(j.get("telecommuting")).lower() == "true" else "",
            description=desc, posted=parse_date(j.get("published_on") or j.get("created_at")),
            pay=find_pay(desc), extra={"board": token},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out: list[Listing] = []
    boards = ctx.companies_for("workable")
    ok = 0
    for c in boards:
        if ctx.out_of_time():
            ctx.note(KEY, "stopped early: run time budget reached")
            break
        try:
            out.extend(board(ctx, c["token"], c.get("name", "")))
            ok += 1
        except (Blocked, FetchError) as e:
            ctx.board_error(KEY, c["token"], e)
            if isinstance(e, Blocked) and "429" in str(e):
                ctx.note(KEY, f"stopped after a rate-limit (HTTP 429) at board {c['token']}")
                break
    if boards and ok == 0:
        raise FetchError(f"no Workable board could be read ({len(ctx.board_errors.get(KEY, {}))} tried; see board_error_examples)")
    ctx.note(KEY, f"{ok}/{len(boards)} boards read")
    return out
