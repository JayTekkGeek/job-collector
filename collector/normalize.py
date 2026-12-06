"""Text helpers: slugs, ids, dates, HTML to text, ATS link detection."""
from __future__ import annotations

import html as htmllib
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from urllib.parse import unquote, urlparse

from selectolax.lexbor import LexborHTMLParser


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return re.sub(r"-{2,}", "-", text).strip("-")


# Words and bracketed bits that describe where/how a job is, not what it is.
_TITLE_NOISE = re.compile(
    r"\((?:[^)]*\b(?:remote|hybrid|on-?site|us|usa|united states|north america|americas|canada|"
    r"emea|uk|europe|latam|apac|full[- ]time|part[- ]time|contract|nyc|new york|anywhere|"
    r"et|ct|pt|est|pst)\b[^)]*)\)",
    re.I,
)
_TRAILING_LOC = re.compile(
    r"\s*[-–—|,]\s*(?:remote|hybrid|on-?site|us|usa|united states|north america|americas|"
    r"us remote|remote us|remote,? (?:us|usa|united states)|anywhere|nyc|new york(?:, ny)?)\s*$",
    re.I,
)


def clean_title(title: str) -> str:
    """Title without location/work-mode decorations, for ids and duplicate matching."""
    t = htmllib.unescape(title or "").strip()
    for _ in range(3):
        t2 = _TITLE_NOISE.sub("", t)
        t2 = _TRAILING_LOC.sub("", t2)
        t2 = re.sub(r"\s{2,}", " ", t2).strip(" -–—|,")
        if t2 == t:
            break
        t = t2
    return t or (title or "").strip()


_COMPANY_SUFFIX = re.compile(
    r"[,.]?\s+(?:inc|incorporated|llc|l\.l\.c|ltd|limited|corp|corporation|co|gmbh|plc|pbc|s\.a|sa|ag|bv|oy)\.?$",
    re.I,
)


def clean_company(company: str) -> str:
    c = htmllib.unescape(company or "").strip()
    c = re.sub(r"\s+", " ", c)
    for _ in range(2):
        c = _COMPANY_SUFFIX.sub("", c).strip()
    return c


def make_id(company: str, title: str) -> str:
    """company slug + title slug, matching the tracker's doc ids."""
    return f"{slugify(clean_company(company))}-{slugify(clean_title(title))}".strip("-")


def merge_key(company: str, title: str) -> str:
    c = slugify(clean_company(company))
    c = re.sub(r"-(?:ai|hq|app|io|com|inc|technologies|technology|labs|software)$", "", c)
    t = slugify(clean_title(title))
    t = re.sub(r"\b(jr)\b", "junior", t)
    t = re.sub(r"\b(sr)\b", "senior", t)
    return f"{c}|{t}"


def html_to_text(html: str) -> str:
    if not html:
        return ""
    if "<" not in html and "&lt;" in html:
        html = htmllib.unescape(html)   # Greenhouse returns escaped HTML
    if "<" not in html:
        return re.sub(r"\s+", " ", htmllib.unescape(html)).strip()
    tree = LexborHTMLParser(html)
    for bad in tree.css("script, style"):
        bad.decompose()
    text = tree.body.text(separator=" ") if tree.body else tree.text(separator=" ")
    return re.sub(r"\s+", " ", text).strip()


def excerpt(text: str, n: int = 600) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text[:n]


def parse_date(value) -> date | None:
    """Accepts ISO strings, RFC 822 strings, epoch seconds/millis, date/datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).date() if value.tzinfo else value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip().isdigit()):
        n = float(value)
        if n > 1e11:          # milliseconds
            n /= 1000
        try:
            return datetime.fromtimestamp(n, tz=timezone.utc).date()
        except (OverflowError, OSError, ValueError):
            return None
    s = str(value).strip()
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d.astimezone(timezone.utc).date() if d.tzinfo else d.date()
    except ValueError:
        pass
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    from email.utils import parsedate_to_datetime
    try:
        d = parsedate_to_datetime(s)
        return d.astimezone(timezone.utc).date() if d.tzinfo else d.date()
    except (TypeError, ValueError, IndexError):
        pass
    for fmt in ("%d/%m/%Y", "%m/%d/%Y", "%B %d, %Y", "%b %d, %Y", "%d %b %Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


_REL = re.compile(
    r"(?:(about|over|almost|less than)\s+)?(an?|one|\d+)\s+(minute|hour|day|week|month|year)s?(?:\s+ago)?",
    re.I,
)


def parse_relative(text: str, today: date) -> date | None:
    """'5 days', 'about 1 month', 'Yesterday', '5 Hours Ago', '4w' -> a date."""
    if not text:
        return None
    s = text.strip().lower()
    s = re.sub(r"^(reposted|posted|first seen)\s+", "", s)
    s = re.sub(r"(\d)\s*(wks?|weeks?)\b", r"\1 weeks", s)
    s = re.sub(r"(\d)\s*(hrs?|hours?)\b", r"\1 hours", s)
    s = re.sub(r"(\d)\s*(mins?)\b", r"\1 minutes", s)
    s = re.sub(r"(\d)\s*(mos?|mths?)\b", r"\1 months", s)
    s = re.sub(r"(\d)\s*(yrs?)\b", r"\1 years", s)
    s = re.sub(r"(\d)\s*(d)\s+ago\b", r"\1 days ago", s)
    if s in ("today", "just now", "new") or "hour" in s or "minute" in s:
        return today
    if s == "yesterday":
        return today - timedelta(days=1)
    m = re.fullmatch(r"(\d+)\s*([hdwmy])", s)
    if m:
        n, unit = int(m[1]), m[2]
        days = {"h": 0, "d": n, "w": 7 * n, "m": 30 * n, "y": 365 * n}[unit]
        return today - timedelta(days=days)
    m = _REL.search(s)
    if not m:
        return None
    qual, n, unit = m[1], m[2], m[3]
    n = 1 if n in ("a", "an", "one") else int(n)
    days = {"minute": 0, "hour": 0, "day": n, "week": 7 * n, "month": 30 * n, "year": 365 * n}[unit]
    if qual == "over":
        days += 1
    return today - timedelta(days=days)


# ---- ATS link detection ----------------------------------------------------

_ATS_PATTERNS = [
    ("greenhouse", re.compile(r"https?://(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_app\?for=)?([A-Za-z0-9_-]+)(?:/jobs/(\d+))?", re.I)),
    ("greenhouse", re.compile(r"https?://boards-api\.greenhouse\.io/v1/boards/([A-Za-z0-9_-]+)", re.I)),
    ("lever", re.compile(r"https?://jobs(?:\.eu)?\.lever\.co/([A-Za-z0-9_.-]+)(?:/([0-9a-f-]{36}))?", re.I)),
    ("ashby", re.compile(r"https?://jobs\.ashbyhq\.com/([^/?#\"'<> ]+)(?:/([0-9a-f-]{36}))?", re.I)),
    ("workable", re.compile(r"https?://apply\.workable\.com/([A-Za-z0-9_-]+)(?:/j/([A-Z0-9]+))?", re.I)),
    ("smartrecruiters", re.compile(r"https?://jobs\.smartrecruiters\.com/([A-Za-z0-9_-]+)(?:/(\d+))?", re.I)),
    ("rippling", re.compile(r"https?://ats\.rippling\.com/([A-Za-z0-9_-]+)/jobs(?:/([0-9a-f-]{36}))?", re.I)),
    ("breezy", re.compile(r"https?://([a-z0-9-]+)\.breezy\.hr(?:/p/([A-Za-z0-9-]+))?", re.I)),
    ("personio", re.compile(r"https?://([a-z0-9-]+)\.jobs\.personio\.(?:de|com)(?:/job/(\d+))?", re.I)),
]

_NOT_TOKENS = {"embed", "jobs", "j", "api", "v1", "www", "app", "boards", "careers", "p"}


def detect_ats(url: str) -> tuple[str, str, bool] | None:
    """Return (ats, board token, is_posting_link) for an ATS URL, else None."""
    if not url:
        return None
    for ats, pat in _ATS_PATTERNS:
        m = pat.search(url)
        if m:
            token = unquote(m.group(1)).strip()
            if not token or token.lower() in _NOT_TOKENS:
                continue
            posting = bool(m.lastindex and m.lastindex >= 2 and m.group(2))
            return ats, token, posting
    return None


def host_of(url: str) -> str:
    try:
        return urlparse(url).netloc.lower()
    except ValueError:
        return ""


def format_pay(lo, hi, currency: str = "USD", period: str = "") -> str:
    def fmt(v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return None
        if v <= 0:
            return None
        if v >= 1000:
            return f"{v / 1000:.0f}K" if v % 1000 == 0 or v >= 10000 else f"{v:,.0f}"
        return f"{v:,.2f}".rstrip("0").rstrip(".")
    a, b = fmt(lo), fmt(hi)
    if not a and not b:
        return ""
    sym = {"USD": "$", "CAD": "CA$", "EUR": "€", "GBP": "£"}.get((currency or "USD").upper(), (currency or "") + " ")
    rng = f"{sym}{a}–{sym}{b}" if a and b and a != b else f"{sym}{a or b}"
    per = {"year": "/yr", "annual": "/yr", "yearly": "/yr", "hour": "/hr", "hourly": "/hr", "month": "/mo"}.get(
        (period or "").lower().replace("per-", "").replace("-salary", ""), "")
    return rng + per


_PAY_RE = re.compile(
    r"(?:US)?\$\s?\d{1,3}(?:,\d{3})+(?:\.\d{2})?\s*[kK]?"
    r"(?:\s*(?:-|–|—|to)\s*(?:US)?\$?\s?\d{1,3}(?:,\d{3})+(?:\.\d{2})?\s*[kK]?)?"
    r"|(?:US)?\$\s?\d{2,3}\s*[kK](?:\s*(?:-|–|—|to)\s*\$?\s?\d{2,3}\s*[kK])?"
    r"|\$\s?\d{2,3}(?:\.\d{2})?\s*(?:-|–|to)\s*\$?\s?\d{2,3}(?:\.\d{2})?\s*(?:/|per\s*)(?:hr|hour)",
)


def find_pay(text: str) -> str:
    """First salary-looking range in free text, as written ('$60,000 - $75,000')."""
    m = _PAY_RE.search(text or "")
    return re.sub(r"\s+", " ", m.group(0)).strip() if m else ""
