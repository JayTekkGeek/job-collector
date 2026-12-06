"""Greenhouse job boards (public API, no key):
https://boards-api.greenhouse.io/v1/boards/<token>/jobs?content=true"""
from __future__ import annotations

from . import Context
from ..http import Blocked, FetchError
from ..models import Listing
from ..normalize import find_pay, html_to_text, parse_date

NAME = "Greenhouse"
METHOD = "API"
KEY = "greenhouse"


def board(ctx: Context, token: str, fallback_name: str = "") -> list[Listing]:
    data = ctx.fetcher.get_json(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs",
                                params={"content": "true"})
    out = []
    for j in data.get("jobs", []):
        desc = html_to_text(j.get("content") or "")
        loc = (j.get("location") or {}).get("name") or ""
        offices = ", ".join(o.get("name", "") for o in j.get("offices") or [] if o.get("name"))
        if offices and offices.lower() not in loc.lower():
            loc = f"{loc}; {offices}" if loc else offices
        out.append(Listing(
            source=NAME,
            company=j.get("company_name") or fallback_name or token,
            title=j.get("title") or "",
            url=j.get("absolute_url") or "",
            employer_url=j.get("absolute_url") or "",
            ats="greenhouse",
            location=loc,
            description=desc,
            posted=parse_date(j.get("first_published") or j.get("updated_at")),
            pay=find_pay(desc),
            extra={"board": token},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out: list[Listing] = []
    boards = ctx.companies_for("greenhouse")[: int(ctx.settings(KEY).get("max_boards", 400))]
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
        raise FetchError(f"no Greenhouse board could be read ({len(ctx.board_errors.get(KEY, {}))} tried; see board_error_examples)")
    ctx.note(KEY, f"{ok}/{len(boards)} boards read")
    return out
