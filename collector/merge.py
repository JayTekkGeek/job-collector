"""Turn kept listings into feed roles: merge duplicates across sources by
normalized company + title, preferring the employer's own posting."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date

from .filters import Decision, find_tools
from .models import Listing
from .normalize import clean_company, detect_ats, excerpt, make_id, merge_key

ATS_SOURCES = {"Greenhouse", "Lever", "Ashby", "Workable", "SmartRecruiters", "Rippling", "Breezy", "Personio"}


def _best_company(names: list[str]) -> str:
    names = [clean_company(n) for n in names if n]
    if not names:
        return ""
    counts = Counter(names)
    # Prefer properly written names ("Process Street") over board tokens ("processstreet").
    return max(counts, key=lambda n: (any(ch.isupper() for ch in n) or " " in n, counts[n], len(n)))


def merge(kept: list[tuple[Listing, Decision]], filters_cfg: dict) -> list[dict]:
    groups: dict[str, list[tuple[Listing, Decision]]] = defaultdict(list)
    for item in kept:
        groups[merge_key(item[0].company, item[0].title)].append(item)

    roles: dict[str, dict] = {}
    for items in groups.values():
        role = _merge_group(items, filters_cfg)
        if role["id"] in roles:                       # two keys, same tracker id
            items = roles[role["id"]]["_items"] + items
            role = _merge_group(items, filters_cfg)
        roles[role["id"]] = role
    return list(roles.values())


def _merge_group(items: list[tuple[Listing, Decision]], filters_cfg: dict) -> dict:
    # Employer-board listings first, then listings that found an employer link.
    items = sorted(items, key=lambda it: (it[0].source not in ATS_SOURCES, not it[0].employer_url))
    primary, pdec = items[0]
    company = _best_company([l.company for l, _ in items])
    title = primary.title.strip()

    employer_url = next((l.employer_url for l, _ in items if l.employer_url), "")
    url = employer_url or primary.url
    ats_info = detect_ats(employer_url) if employer_url else None
    ats = ats_info[0] if ats_info else (primary.ats or ("employer_site" if employer_url else ""))

    dates = [l.posted for l, _ in items if l.posted]
    ats_dates = [l.posted for l, _ in items if l.posted and l.source in ATS_SOURCES]
    posted: date | None = min(ats_dates) if ats_dates else (min(dates) if dates else None)

    found_on = list(dict.fromkeys(l.source for l, _ in items))
    board_links = {}
    for l, _ in items:
        link = l.extra.get("board_url") or (l.url if l.url != employer_url else "") or l.detail_url
        if link and l.source not in board_links and l.source not in ATS_SOURCES:
            board_links[l.source] = link

    location = next((l.location for l, _ in items if l.source in ATS_SOURCES and l.location), "") or \
        next((l.location for l, _ in items if l.location), "")
    work_mode = pdec.work_mode or next((d.work_mode for _, d in items if d.work_mode), "")
    if work_mode == "Unknown":
        work_mode = next((d.work_mode for _, d in items if d.work_mode not in ("", "Unknown")), "Unknown")

    descs = [l.description for l, _ in items if l.description]
    description = max(descs, key=len) if descs else ""
    pay = next((l.pay for l, _ in items if l.pay and l.source in ATS_SOURCES), "") or \
        next((l.pay for l, _ in items if l.pay), "") or "Not listed"

    years = [d.years_min for _, d in items if d.years_min is not None]
    years_min = max(years) if years else None
    phrase = next((d.years_phrase for _, d in items if d.years_min == years_min and d.years_phrase), "")
    experience = f"{years_min}+ years" if years_min is not None else pdec.experience or "Not listed"
    if years_min is not None and years_min <= 1 and pdec.experience == "Early career":
        experience = "Early career"

    flags: list[str] = []
    for _, d in items:
        for f in d.flags:
            if f not in flags:
                flags.append(f)
    if posted is not None and "no_date" in flags:
        flags.remove("no_date")
    if years_min is not None and "years_unknown" in flags:
        flags.remove("years_unknown")
    if not employer_url:
        flags.append("board_link_only")

    role_type = Counter(d.role_type for _, d in items).most_common(1)[0][0]
    return {
        "id": make_id(company, title),
        "company": company,
        "title": title,
        "role_type": role_type,
        "url": url,
        "ats": ats,
        "location": location or "Not listed",
        "work_mode": work_mode or "Unknown",
        "pay": pay,
        "experience": experience,
        "years_asked": years_min,
        "years_phrase": phrase,
        "tools": find_tools(description, filters_cfg),
        "posted": posted.isoformat() if posted else None,
        "first_seen": None,           # filled in by run.py from state/seen.json
        "found_on": found_on,
        "board_links": board_links,
        "flags": flags,
        "description_excerpt": excerpt(description, 600),
        "_items": items,
    }
