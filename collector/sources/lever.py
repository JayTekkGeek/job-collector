"""Lever job boards (public API): https://api.lever.co/v0/postings/<token>?mode=json"""
from __future__ import annotations

from . import Context
from ..http import Blocked, FetchError
from ..models import Listing
from ..normalize import find_pay, format_pay, html_to_text, parse_date

NAME = "Lever"
METHOD = "API"
KEY = "lever"


def board(ctx: Context, token: str, fallback_name: str = "") -> list[Listing]:
    data = ctx.fetcher.get_json(f"https://api.lever.co/v0/postings/{token}", params={"mode": "json"})
    if not isinstance(data, list):
        raise FetchError(f"unexpected Lever response for {token}")
    out = []
    for j in data:
        cats = j.get("categories") or {}
        parts = [j.get("descriptionPlain") or html_to_text(j.get("description") or "")]
        for lst in j.get("lists") or []:
            parts.append(f"{lst.get('text', '')}: {html_to_text(lst.get('content') or '')}")
        parts.append(j.get("additionalPlain") or "")
        desc = " ".join(p for p in parts if p)
        sr = j.get("salaryRange") or {}
        pay = format_pay(sr.get("min"), sr.get("max"), sr.get("currency") or "USD", sr.get("interval") or "") if sr else ""
        locs = cats.get("allLocations") or []
        loc = cats.get("location") or ""
        if locs:
            loc = "; ".join(dict.fromkeys([loc] + [l for l in locs if l]))
        if j.get("country"):
            loc = f"{loc} ({j['country']})" if loc else j["country"]
        wt = (j.get("workplaceType") or "").lower()
        out.append(Listing(
            source=NAME,
            company=fallback_name or token,
            title=j.get("text") or "",
            url=j.get("hostedUrl") or "",
            employer_url=j.get("hostedUrl") or "",
            ats="lever",
            location=loc.strip("; "),
            workplace={"remote": "remote", "hybrid": "hybrid", "on-site": "onsite", "onsite": "onsite"}.get(wt, ""),
            description=desc,
            posted=parse_date(j.get("createdAt")),
            pay=pay or find_pay(desc),
            extra={"board": token},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    out: list[Listing] = []
    boards = ctx.companies_for("lever")[: int(ctx.settings(KEY).get("max_boards", 200))]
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
        raise FetchError(f"no Lever board could be read ({len(ctx.board_errors.get(KEY, {}))} tried; see board_error_examples)")
    ctx.note(KEY, f"{ok}/{len(boards)} boards read")
    return out
