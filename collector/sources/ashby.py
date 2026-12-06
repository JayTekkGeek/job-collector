"""Ashby job boards (public posting API):
https://api.ashbyhq.com/posting-api/job-board/<token>?includeCompensation=true"""
from __future__ import annotations

from urllib.parse import quote

from . import Context
from ..http import Blocked, FetchError
from ..models import Listing
from ..normalize import find_pay, html_to_text, parse_date

NAME = "Ashby"
METHOD = "API"
KEY = "ashby"


def board(ctx: Context, token: str, fallback_name: str = "") -> list[Listing]:
    data = ctx.fetcher.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{quote(token)}",
                                params={"includeCompensation": "true"})
    if not isinstance(data, dict) or "jobs" not in data:
        raise FetchError(f"unexpected Ashby response for {token}")
    out = []
    for j in data["jobs"]:
        if j.get("isListed") is False:
            continue
        desc = j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml") or "")
        locs = [j.get("location") or ""]
        for s in j.get("secondaryLocations") or []:
            if isinstance(s, dict) and s.get("location"):
                locs.append(s["location"])
        addr = ((j.get("address") or {}).get("postalAddress") or {})
        country = addr.get("addressCountry") or ""
        loc = "; ".join(dict.fromkeys(l for l in locs if l))
        if country and country.lower() not in loc.lower():
            loc = f"{loc} ({country})" if loc else country
        wt = (j.get("workplaceType") or "").lower()
        workplace = {"remote": "remote", "hybrid": "hybrid", "onsite": "onsite", "on-site": "onsite"}.get(wt, "")
        if not workplace and j.get("isRemote"):
            workplace = "remote"
        comp = (j.get("compensation") or {}).get("compensationTierSummary") or ""
        out.append(Listing(
            source=NAME,
            company=fallback_name or token,
            title=j.get("title") or "",
            url=j.get("jobUrl") or "",
            employer_url=j.get("jobUrl") or "",
            ats="ashby",
            location=loc,
            workplace=workplace,
            description=desc,
            posted=parse_date(j.get("publishedAt")),
            pay=comp or find_pay(desc),
            extra={"board": token},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out: list[Listing] = []
    boards = ctx.companies_for("ashby")[: int(ctx.settings(KEY).get("max_boards", 300))]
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
        raise FetchError(f"no Ashby board could be read ({len(ctx.board_errors.get(KEY, {}))} tried; see board_error_examples)")
    ctx.note(KEY, f"{ok}/{len(boards)} boards read")
    return out
