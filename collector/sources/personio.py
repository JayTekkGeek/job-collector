"""Personio boards (public XML feed): https://<token>.jobs.personio.de/xml"""
from __future__ import annotations

import xml.etree.ElementTree as ET

from . import Context
from ..http import Blocked, FetchError, Skipped
from ..models import Listing
from ..normalize import html_to_text, parse_date

NAME = "Personio"
METHOD = "XML feed"
KEY = "personio"


def board(ctx: Context, token: str, fallback_name: str = "") -> list[Listing]:
    xml = ctx.fetcher.get_text(f"https://{token}.jobs.personio.de/xml", params={"language": "en"})
    try:
        root = ET.fromstring(xml.encode("utf-8"))
    except ET.ParseError as e:
        raise FetchError(f"bad Personio XML for {token}") from e
    out = []
    for p in root.iter("position"):
        pid = (p.findtext("id") or "").strip()
        desc = " ".join(html_to_text(d.findtext("value") or "") for d in p.iter("jobDescription"))
        offices = [o.text for o in p.iter("office") if o.text]
        url = f"https://{token}.jobs.personio.de/job/{pid}"
        out.append(Listing(
            source=NAME, company=(p.findtext("subcompany") or fallback_name or token).strip(),
            title=(p.findtext("name") or "").strip(), url=url, employer_url=url, ats="personio",
            location="; ".join(offices), description=desc,
            posted=parse_date(p.findtext("createdAt")), extra={"board": token},
        ))
    return out


def collect(ctx: Context) -> list[Listing]:
    boards = ctx.companies_for("personio")
    if not boards:
        raise Skipped("no Personio companies in config/companies.yml yet")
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
        raise FetchError(f"no Personio board could be read ({len(ctx.board_errors.get(KEY, {}))} tried; see board_error_examples)")
    return out
