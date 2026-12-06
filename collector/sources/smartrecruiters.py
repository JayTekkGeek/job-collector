"""SmartRecruiters boards (public Posting API):
https://api.smartrecruiters.com/v1/companies/<token>/postings

Note (2026-12-06): api.smartrecruiters.com/robots.txt disallows all crawlers
except LinkedInBot, so this source is skipped and logged as blocked until that
changes. It costs nothing to leave enabled."""
from __future__ import annotations

from . import Context
from ..http import Blocked, FetchError, Skipped
from ..models import Listing
from ..normalize import parse_date

NAME = "SmartRecruiters"
METHOD = "API"
KEY = "smartrecruiters"


def board(ctx: Context, token: str, fallback_name: str = "") -> list[Listing]:
    out, offset = [], 0
    while True:
        data = ctx.fetcher.get_json(f"https://api.smartrecruiters.com/v1/companies/{token}/postings",
                                    params={"limit": 100, "offset": offset})
        for j in data.get("content", []):
            loc = j.get("location") or {}
            url = f"https://jobs.smartrecruiters.com/{token}/{j.get('id')}"
            out.append(Listing(
                source=NAME, company=(j.get("company") or {}).get("name") or fallback_name or token,
                title=j.get("name") or "", url=url, employer_url=url, ats="smartrecruiters",
                location=loc.get("fullLocation") or ", ".join(x for x in (loc.get("city"), loc.get("region"), loc.get("country")) if x),
                workplace="remote" if loc.get("remote") else "hybrid" if loc.get("hybrid") else "",
                posted=parse_date(j.get("releasedDate")), extra={"board": token},
            ))
        offset += 100
        if offset >= int(data.get("totalFound", 0)) or offset >= 500:
            break
    return out


def collect(ctx: Context) -> list[Listing]:
    boards = ctx.companies_for("smartrecruiters")
    if not boards:
        raise Skipped("no SmartRecruiters companies in config/companies.yml yet")
    if not ctx.fetcher.allowed("https://api.smartrecruiters.com/v1/companies/x/postings"):
        raise Blocked("robots.txt on api.smartrecruiters.com disallows crawlers")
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
        raise FetchError(f"no SmartRecruiters board could be read ({len(ctx.board_errors.get(KEY, {}))} tried; see board_error_examples)")
    return out
