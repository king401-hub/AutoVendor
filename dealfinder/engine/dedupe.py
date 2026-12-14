# Copied from the AutoVendor engine. Keep in step with services/local-engine.
"""Repost / duplicate detection. Deterministic and explainable; no AI.

Two kinds of relationship:
  * same_listing  - same seller reposted (near-identical text, no conflicting make/model/year).
                    Folded into the original listing; a changed price is recorded as history.
  * possible_dup  - a different seller advertises what looks like the same car (same make, model,
                    year and price, similar wording). Only linked and flagged - never hidden,
                    because brokers legitimately re-advertise other people's cars.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .extraction import Extraction

SAME_SELLER_SIMILARITY = 0.85
UNKNOWN_ATTRS_SIMILARITY = 0.92     # stricter when make/model/year are all unknown
CROSS_SELLER_SIMILARITY = 0.55

_PHONE = re.compile(r"(?<!\d)(?:\+?234|0)[\s\-]?[789]\d{2}[\s\-]?\d{3}[\s\-]?\d{4}(?!\d)|\+\d[\d\s\-]{8,}\d")


def tokens(text: str) -> frozenset[str]:
    t = _PHONE.sub(" ", text.lower())
    return frozenset(re.findall(r"[a-z0-9]+", t))


def similarity(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _conflict(ex: Extraction, row: dict) -> bool:
    """Both sides state a value and the values differ."""
    for new, old in ((ex.make, row["make"]), (ex.model, row["model"]), (ex.year, row["year"])):
        if new is not None and old is not None and str(new).lower() != str(old).lower():
            return True
    return False


@dataclass
class DupResult:
    kind: str                       # "new" | "same_listing" | "possible_dup"
    listing_id: str | None = None
    similarity: float = 0.0


def find_duplicate(rows: list[dict], ex: Extraction, text: str, sender: str | None) -> DupResult:
    """rows: earlier listings from the same group, oldest first."""
    mine = tokens(text)

    possible: DupResult | None = None
    for row in rows:
        if _conflict(ex, row):
            continue
        sim = similarity(mine, tokens(row["text"]))
        attrs_known = any(v is not None for v in (ex.make, ex.model, ex.year))
        if row["sender_display"] == sender:       # None == None: re-shared text with no known sender
            if sim >= (SAME_SELLER_SIMILARITY if attrs_known else UNKNOWN_ATTRS_SIMILARITY):
                return DupResult("same_listing", row["id"], sim)
        elif (possible is None and ex.make and ex.model and ex.year and ex.asking_price is not None
              and (row["make"], row["model"], row["year"], row["asking_price"])
              == (ex.make, ex.model, ex.year, ex.asking_price)
              and sim >= CROSS_SELLER_SIMILARITY):
            possible = DupResult("possible_dup", row["id"], sim)
    return possible or DupResult("new")
