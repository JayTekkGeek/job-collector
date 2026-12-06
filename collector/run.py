"""Daily run: collect every source, filter, merge, and write feed/ and state/.

    python -m collector.run                 # full run
    python -m collector.run --only nodesk   # one or more sources (comma separated), for testing
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import sources as src_pkg
from .filters import evaluate, load_filters, load_public_companies, prefilter
from .http import Blocked, FetchError, Fetcher, Skipped
from .merge import merge
from .normalize import detect_ats

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
FEED = ROOT / "feed"
STATE = ROOT / "state"
TZ = ZoneInfo("America/New_York")
RUN_BUDGET_SECONDS = 11 * 60          # leave room under the 15-minute target
DISCOVERABLE = {"greenhouse", "lever", "ashby", "workable", "rippling", "breezy", "personio", "smartrecruiters"}
MAX_DISCOVERED = 800

log = logging.getLogger("collector")


# ---- small file helpers ------------------------------------------------------------

def read_json(path: Path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    tmp.replace(path)


def load_companies() -> tuple[list[dict], dict]:
    with open(CONFIG / "companies.yml", encoding="utf-8") as f:
        configured = (yaml.safe_load(f) or {}).get("companies") or []
    discovered = read_json(STATE / "discovered_companies.json", {})
    known = {(c.get("ats"), str(c.get("token", "")).lower()) for c in configured}
    merged = list(configured)
    for key, c in discovered.items():
        if c.get("failures", 0) >= 3:
            continue                    # board kept failing; remembered so it isn't re-added
        if (c.get("ats"), str(c.get("token", "")).lower()) not in known:
            merged.append({**c, "discovered": True})
    return merged, discovered


# ---- one source ------------------------------------------------------------------

def run_source(mod, ctx: src_pkg.Context, filters_cfg: dict) -> dict:
    key = getattr(mod, "KEY", mod.__name__.rsplit(".", 1)[-1])
    started = time.monotonic()
    result = {"key": key, "name": mod.NAME, "method": mod.METHOD, "listings": [], "status": "ok",
              "error": None, "details_opened": 0}
    if ctx.settings(key).get("enabled", True) is False:
        result.update(status="disabled")
        return result
    try:
        listings = mod.collect(ctx)
        # Open board pages for matching listings that lack the employer link or a date.
        enrich = getattr(mod, "enrich", None)
        if enrich:
            budget = int(ctx.settings(key).get("max_details", 30))
            blocked_in_a_row = 0
            for l in listings:
                if budget <= 0 or ctx.out_of_time():
                    break
                if blocked_in_a_row >= 3:
                    ctx.note(key, "stopped opening job pages: the site refused 3 in a row")
                    break
                if l.detail_url and (not l.employer_url or not l.posted) and prefilter(l, filters_cfg):
                    budget -= 1
                    result["details_opened"] += 1
                    try:
                        enrich(ctx, l)
                        blocked_in_a_row = 0
                    except Blocked as e:
                        blocked_in_a_row += 1
                        log.info("%s: detail page refused: %s", key, e)
                    except FetchError as e:
                        log.info("%s: detail page failed: %s", key, e)
                    except Exception as e:     # a parsing surprise on one page must not sink the source
                        log.warning("%s: detail parse error on %s: %r", key, l.detail_url, e)
        result["listings"] = listings
    except Skipped as e:
        result.update(status="skipped", error=str(e))
    except Blocked as e:
        result.update(status="blocked", error=str(e))
    except FetchError as e:
        result.update(status="failed", error=str(e))
    except Exception as e:                      # fail soft: never let one source stop the run
        log.exception("%s crashed", key)
        result.update(status="failed", error=f"{type(e).__name__}: {e}"[:300])
    result["seconds"] = round(time.monotonic() - started, 1)
    log.info("%-18s %-8s %4d listings  %5.1fs  %s", key, result["status"], len(result["listings"]),
             result["seconds"], result["error"] or "")
    return result


# ---- main ---------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", help="comma-separated source keys to run (testing)")
    ap.add_argument("--dry-run", action="store_true", help="don't write feed/ or state/")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--debug-dump", help="write every target-role listing and why it was kept/dropped to this file")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    t0 = time.monotonic()
    now = datetime.now(TZ)
    today = now.date()

    filters_cfg = load_filters()
    with open(CONFIG / "sources.yml", encoding="utf-8") as f:
        sources_cfg = yaml.safe_load(f) or {}
    companies, discovered = load_companies()
    public = load_public_companies()
    seen = read_json(STATE / "seen.json", {})
    prev_feed = read_json(FEED / "candidates.json", {})

    fetcher = Fetcher(delay=1.0)
    ctx = src_pkg.Context(fetcher=fetcher, filters=filters_cfg, sources_cfg=sources_cfg,
                          companies=companies, today=today, deadline=t0 + RUN_BUDGET_SECONDS)
    modules = src_pkg.load_all()
    if args.only:
        wanted = {k.strip() for k in args.only.split(",")}
        modules = [m for m in modules if m.KEY in wanted]

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda m: run_source(m, ctx, filters_cfg), modules))
    fetcher.close()

    # ---- discover new company boards from employer links
    new_boards = 0
    known = {(c.get("ats"), str(c.get("token", "")).lower()) for c in companies}
    for r in results:
        for l in r["listings"]:
            info = detect_ats(l.employer_url)
            if not info or info[0] not in DISCOVERABLE or len(discovered) >= MAX_DISCOVERED:
                continue
            ats, token, _ = info
            k = (ats, token.lower())
            if k in known or not l.company:
                continue
            known.add(k)
            discovered[f"{ats}:{token.lower()}"] = {"name": l.company.strip(), "ats": ats, "token": token,
                                                    "found_via": r["name"], "added": today.isoformat()}
            new_boards += 1

    # ---- remember which discovered boards keep failing (404 etc.)
    ran = {r["key"] for r in results if r["status"] in ("ok", "failed")}
    for c in discovered.values():
        ats = c.get("ats")
        if ats not in ran or c.get("failures", 0) >= 3:
            continue
        if c.get("token") in (ctx.board_errors.get(ats) or {}):
            c["failures"] = c.get("failures", 0) + 1
        elif c.get("added") != today.isoformat():
            c.pop("failures", None)

    # ---- filter
    kept, dump = [], []
    for r in results:
        r["matches"] = 0
        for l in r["listings"]:
            if not l.company or not l.title:
                continue
            d = evaluate(l, filters_cfg, today, public)
            if d.keep:
                kept.append((l, d))
                r["matches"] += 1
            if args.debug_dump and d.role_type:
                dump.append({"source": l.source, "company": l.company, "title": l.title, "location": l.location,
                             "workplace": l.workplace, "posted": str(l.posted), "keep": d.keep, "reason": d.reason,
                             "flags": d.flags, "work_mode": d.work_mode, "years": d.years_min,
                             "years_phrase": d.years_phrase, "url": l.employer_url or l.url})
    if args.debug_dump:
        write_json(Path(args.debug_dump), dump)

    roles = merge(kept, filters_cfg)

    # ---- first_seen bookkeeping
    today_s = today.isoformat()
    for role in roles:
        entry = seen.get(role["id"])
        if entry is None:
            entry = seen[role["id"]] = {"first_seen": today_s}
        entry["last_seen"] = today_s
        role["first_seen"] = entry["first_seen"]
    cutoff_seen = (today - timedelta(days=180)).isoformat()
    seen = {k: v for k, v in seen.items() if v.get("last_seen", v.get("first_seen", "")) >= cutoff_seen}

    ok_sources = [r for r in results if r["status"] == "ok"]
    failed_names = {r["name"] for r in results if r["status"] in ("failed", "blocked")}
    window = int(filters_cfg.get("feed_window_days", 7))
    window_start = (today - timedelta(days=window - 1)).isoformat()

    feed_roles = [r for r in roles if r["first_seen"] >= window_start]
    # Keep roles from yesterday's feed whose only sources failed today, so one bad
    # day at a board doesn't make its roles vanish.
    current_ids = {r["id"] for r in feed_roles}
    carried = 0
    for old in prev_feed.get("roles", []):
        if old.get("id") in current_ids or old.get("first_seen", "") < window_start:
            continue
        if set(old.get("found_on", [])) and set(old.get("found_on", [])) <= failed_names:
            old = dict(old)
            old["flags"] = list(dict.fromkeys(list(old.get("flags", [])) + ["carried_over"]))
            feed_roles.append(old)
            carried += 1
    feed_roles.sort(key=lambda r: (r["first_seen"], r.get("posted") or ""), reverse=True)
    feed_roles = feed_roles[: int(filters_cfg.get("feed_max_roles", 300))]
    for r in feed_roles:
        r.pop("_items", None)
    new_today = sum(1 for r in feed_roles if r["first_seen"] == today_s)

    all_failed = not ok_sources
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    coverage = {
        "generated_at": generated,
        "run_date": today_s,
        "run_status": "failed" if all_failed else "ok",
        "duration_seconds": round(time.monotonic() - t0, 1),
        "requests_made": fetcher.requests_made,
        "sources_ok": len(ok_sources),
        "sources_failed": sorted(failed_names),
        "new_board_tokens_discovered": new_boards,
        "sources": {},
    }
    for r in results:
        cov = {
            "name": r["name"],
            "method": r["method"],
            "date": today_s,
            "loaded": r["status"] == "ok",
            "status": r["status"],
            "listings_read": len(r["listings"]),
            "matches_kept": r.get("matches", 0),
            "detail_pages_opened": r["details_opened"],
            "seconds": r.get("seconds"),
            "error": r["error"],
        }
        if ctx.notes.get(r["key"]):
            cov["notes"] = ctx.notes[r["key"]]
        be = ctx.board_errors.get(r["key"]) or {}
        if be:
            cov["board_errors"] = len(be)
            cov["board_error_examples"] = dict(list(be.items())[:10])
        coverage["sources"][r["key"]] = cov

    message = (f"collect: {new_today} new, {len(ok_sources)} sources ok, "
               f"{len(failed_names)} failed" + (" (RUN FAILED, kept previous feed)" if all_failed else ""))

    if not args.dry_run:
        if not all_failed:
            write_json(FEED / "candidates.json", {
                "generated_at": generated,
                "run_date": today_s,
                "window_days": window,
                "count": len(feed_roles),
                "new_today": new_today,
                "carried_over": carried,
                "roles": feed_roles,
            })
            write_json(STATE / "seen.json", dict(sorted(seen.items())))
            write_json(STATE / "discovered_companies.json", dict(sorted(discovered.items())))
        write_json(FEED / "coverage.json", coverage)
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a", encoding="utf-8") as f:
                f.write(f"message={message}\n")
                f.write(f"run_status={coverage['run_status']}\n")

    print(message)
    for r in results:
        print(f"  {r['key']:<18} {r['status']:<8} read={len(r['listings']):<5} kept={r.get('matches', 0):<4} "
              f"{r['error'] or ''}")
    print(f"  feed roles: {len(feed_roles)} (new today {new_today}, carried over {carried}); "
          f"new boards discovered: {new_boards}; {coverage['duration_seconds']}s")
    return 1 if all_failed else 0


if __name__ == "__main__":
    sys.exit(main())
