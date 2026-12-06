"""Polite HTTP: one request at a time per site, ~1s apart, robots.txt honored,
a clear user agent, a per-run cache and one retry on timeout. Never signs in,
solves captchas, rotates IPs or pretends to be a browser."""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.robotparser
from urllib.parse import urlparse

import httpx

log = logging.getLogger("collector.http")

USER_AGENT = (
    "job-collector/1.0 (personal daily job digest; "
    "+https://github.com/JayTekkGeek/job-collector)"
)


class Blocked(Exception):
    """The site refused us (robots.txt, 401/403/429, login wall, captcha)."""


class FetchError(Exception):
    pass


class Fetcher:
    # Sites that rate-limit at ~1 request/second get a longer gap.
    SLOW_HOSTS = {"apply.workable.com": 4.0}

    def __init__(self, delay: float = 1.0, timeout: float = 30.0, user_agent: str = USER_AGENT):
        self.delay = delay
        self.user_agent = user_agent
        self.client = httpx.Client(
            headers={"User-Agent": user_agent, "Accept-Language": "en-US,en;q=0.8"},
            timeout=timeout,
            follow_redirects=True,
        )
        self._host_locks: dict[str, threading.Lock] = {}
        self._last_hit: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._cache: dict[tuple, httpx.Response] = {}
        self._meta = threading.Lock()
        self.requests_made = 0

    # -- internals ----------------------------------------------------------
    def _lock_for(self, host: str) -> threading.Lock:
        with self._meta:
            return self._host_locks.setdefault(host, threading.Lock())

    def _wait_turn(self, host: str) -> None:
        last = self._last_hit.get(host)
        if last is not None:
            wait = self.SLOW_HOSTS.get(host, self.delay)
            gap = time.monotonic() - last
            if gap < wait:
                time.sleep(wait - gap)

    def _robots_for(self, scheme: str, host: str):
        if host in self._robots:
            return self._robots[host]
        rp = urllib.robotparser.RobotFileParser()
        try:
            self._wait_turn(host)
            r = self.client.get(f"{scheme}://{host}/robots.txt")
            self._last_hit[host] = time.monotonic()
            # RFC 9309: a 4xx robots.txt means "no rules" (allowed); a 5xx means
            # "unreachable", so assume everything is disallowed.
            if r.status_code >= 500:
                rp.parse(["User-agent: *", "Disallow: /"])
            elif r.status_code >= 400:
                rp = None
            else:
                rp.parse(r.text.splitlines())
        except httpx.HTTPError:
            rp = None
        self._robots[host] = rp
        return rp

    def allowed(self, url: str) -> bool:
        p = urlparse(url)
        with self._lock_for(p.netloc):
            rp = self._robots_for(p.scheme or "https", p.netloc)
        return True if rp is None else rp.can_fetch(self.user_agent, url)

    # -- public -------------------------------------------------------------
    def request(self, method: str, url: str, *, params=None, json_body=None, headers=None,
                check_robots: bool = True, ok_statuses=(200,)) -> httpx.Response:
        key = (method, url, json.dumps(params, sort_keys=True, default=str),
               json.dumps(json_body, sort_keys=True, default=str))
        if key in self._cache:
            return self._cache[key]
        full = str(httpx.URL(url, params=params)) if params else url
        if check_robots and not self.allowed(full):
            raise Blocked(f"robots.txt disallows {full}")
        host = urlparse(full).netloc
        with self._lock_for(host):
            resp = None
            for attempt in (1, 2):
                self._wait_turn(host)
                try:
                    resp = self.client.request(method, url, params=params, json=json_body, headers=headers)
                    self.requests_made += 1
                    self._last_hit[host] = time.monotonic()
                    break
                except (httpx.TimeoutException, httpx.RemoteProtocolError) as e:
                    self._last_hit[host] = time.monotonic()
                    if attempt == 2:
                        raise FetchError(f"{type(e).__name__} on {full}") from e
                    log.info("retrying after %s: %s", type(e).__name__, full)
                except httpx.HTTPError as e:
                    self._last_hit[host] = time.monotonic()
                    raise FetchError(f"{type(e).__name__}: {e} ({full})") from e
        if resp.status_code in (401, 403, 429, 999):
            raise Blocked(f"HTTP {resp.status_code} from {host}")
        if resp.status_code not in ok_statuses:
            raise FetchError(f"HTTP {resp.status_code} from {full}")
        self._cache[key] = resp
        return resp

    def get(self, url: str, **kw) -> httpx.Response:
        return self.request("GET", url, **kw)

    def get_json(self, url: str, **kw):
        r = self.get(url, **kw)
        try:
            return r.json()
        except ValueError as e:
            raise FetchError(f"not JSON from {url}") from e

    def get_text(self, url: str, **kw) -> str:
        return self.get(url, **kw).text

    def close(self) -> None:
        self.client.close()


class Skipped(Exception):
    """Nothing to do for this source (e.g. no companies configured, needs JavaScript)."""
