"""VC portfolio job boards that run on Consider (Sequoia, Bessemer, Lightspeed)
and other funds' boards (Greylock, Index, Base10).
Index Ventures' board loads but draws its jobs with JavaScript.

As of 2026-12-06: the Consider boards' robots.txt disallows all crawlers,
Greylock's board redirects to greylock.com whose robots.txt also disallows
crawlers, and Base10's board did not answer. These are checked each run (one
robots.txt request per board) and logged as blocked; if one opens up, its
page is searched for employer posting links."""
from __future__ import annotations

from . import Context, find_employer_link
from ..http import Blocked, FetchError, Skipped
from ..models import Listing

NAME = "VC boards (Consider and others)"
METHOD = "HTML"
KEY = "vc_consider"


def collect(ctx: Context) -> list[Listing]:
    out, ok, blocked = [], [], []
    for b in ctx.settings(KEY).get("boards", []):
        url = b["url"].rstrip("/") + ("/jobs" if "jobs." in b["url"] else "")
        try:
            if not ctx.fetcher.allowed(url):
                raise Blocked("robots.txt disallows crawlers")
            r = ctx.fetcher.get(url)
            if not ctx.fetcher.allowed(str(r.url)):
                raise Blocked(f"redirected to {r.url}, which robots.txt disallows")
            ok.append(b["name"])
            link = find_employer_link(r.text)
            ctx.note(KEY, f"{b['name']}: page loads but its jobs are drawn by JavaScript"
                          + (f" (example link {link})" if link else ""))
        except (Blocked, FetchError) as e:
            ctx.board_error(KEY, b["name"], e)
            blocked.append(b["name"])
    if not ok:
        raise Blocked(f"all boards blocked or unreachable: {', '.join(blocked)}")
    if not out:
        raise Skipped(f"no readable listings; blocked: {', '.join(blocked) or 'none'}; "
                      f"JavaScript-only: {', '.join(ok)}")
    return out
