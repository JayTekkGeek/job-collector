"""Rippling ATS boards (public board API):
https://api.rippling.com/platform/api/ats/v1/board/<token>/jobs
Gives title, link and location only (no date or description)."""
from __future__ import annotations

from . import Context
from ..http import Blocked, FetchError, Skipped
from ..models import Listing

NAME = "Rippling"
METHOD = "API"
KEY = "rippling"


def board(ctx: Context, token: str, fallback_name: str = "") -> list[Listing]:
    data = ctx.fetcher.get_json(f"https://api.rippling.com/platform/api/ats/v1/board/{token}/jobs")
    if not isinstance(data, list):
        raise FetchError(f"unexpected Rippling response for {token}")
    out, seen = [], set()
    for j in data:
        key = (j.get("uuid"), (j.get("workLocation") or {}).get("label"))
        if key in seen:
            continue
        seen.add(key)
        loc = (j.get("workLocation") or {}).get("label") or ""
        out.append(Listing(
            source=NAME, company=fallback_name or token, title=j.get("name") or "",
            url=j.get("url") or "", employer_url=j.get("url") or "", ats="rippling",
            location=loc, extra={"board": token},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    boards = ctx.companies_for("rippling")
    if not boards:
        raise Skipped("no Rippling companies in config/companies.yml yet")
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
        raise FetchError(f"no Rippling board could be read ({len(ctx.board_errors.get(KEY, {}))} tried; see board_error_examples)")
    return out
