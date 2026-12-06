"""The one shape every source returns."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class Listing:
    source: str                     # display name of the source, e.g. "NoDesk"
    company: str
    title: str
    url: str                        # best link we have (employer posting if known)
    location: str = ""
    description: str = ""           # plain text
    posted: date | None = None
    pay: str = ""
    ats: str = ""                   # greenhouse / lever / ashby / ... or "" for board-only
    employer_url: str = ""          # employer's own posting, when we found it
    workplace: str = ""             # "remote" / "hybrid" / "onsite" / "" (as stated by the source)
    remote_board: bool = False      # True when the whole source lists remote jobs only
    detail_url: str = ""            # board page we can open for more details
    extra: dict = field(default_factory=dict)
