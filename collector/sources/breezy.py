"""Breezy HR boards (public JSON feed): https://<token>.breezy.hr/json"""
from __future__ import annotations

from . import Context
from ..http import Blocked, FetchError, Skipped
from ..models import Listing
from ..normalize import parse_date

NAME = "Breezy"
METHOD = "API"
KEY = "breezy"


def board(ctx: Context, token: str, fallback_name: str = "") -> list[Listing]:
    data = ctx.fetcher.get_json(f"https://{token}.breezy.hr/json")
    if not isinstance(data, list):
        raise FetchError(f"unexpected Breezy response for {token}")
    out = []
    for j in data:
        loc = j.get("location") or {}
        loc_name = loc.get("name") if isinstance(loc, dict) else str(loc)
        remote = isinstance(loc, dict) and loc.get("is_remote")
        company = (j.get("company") or {}).get("name") if isinstance(j.get("company"), dict) else None
        sal = j.get("salary")
        out.append(Listing(
            source=NAME, company=company or fallback_name or token, title=j.get("name") or "",
            url=j.get("url") or "", employer_url=j.get("url") or "", ats="breezy",
            location=loc_name or "", workplace="remote" if remote else "",
            posted=parse_date(j.get("published_date")),
            pay=sal if isinstance(sal, str) else "", extra={"board": token},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    boards = ctx.companies_for("breezy")
    if not boards:
        raise Skipped("no Breezy companies in config/companies.yml yet")
    out, ok = [], 0
    for c in boards:
        try:
            out.extend(board(ctx, c["token"], c.get("name", "")))
            ok += 1
        except (Blocked, FetchError) as e:
            ctx.board_error(KEY, c["token"], e)
            if isinstance(e, Blocked) and "429" in str(e):
                ctx.note(KEY, f"stopped after a rate-limit (HTTP 429) at board {c['token']}")
                break
    if ok == 0:
        raise FetchError(f"no Breezy board could be read ({len(ctx.board_errors.get(KEY, {}))} tried; see board_error_examples)")
    return out
