# Copied from the AutoVendor engine. Keep in step with services/local-engine.
"""Deterministic preference matching with a visible, configurable breakdown.

No AI here and no single opaque "deal score". Each active criterion yields a
Check (match / mismatch / unknown). Unknown fields are excluded from the score
and reported as coverage, so a listing is never rewarded or punished for
information it does not contain.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .extraction import Extraction
from .preferences import Criteria

DEFAULT_WEIGHTS = {"vehicle": 30, "year": 20, "budget": 25, "location": 10,
                   "condition": 5, "transmission": 5, "keywords": 5}


@dataclass
class Check:
    criterion: str
    status: str                 # match | mismatch | unknown
    points: int
    possible: int
    note: str


@dataclass
class MatchResult:
    score: int | None           # None when nothing could be checked
    coverage: float             # share of active criteria weight that could be checked
    checks: list[Check] = field(default_factory=list)
    rejected_reason: str | None = None

    def qualifies(self, min_score: int, min_coverage: float = 0.5) -> bool:
        return (self.rejected_reason is None and self.score is not None
                and self.score >= min_score and self.coverage >= min_coverage)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _fmt(n: int) -> str:
    return f"₦{n:,}"


def match(ex: Extraction, c: Criteria, text: str = "",
          weights: dict[str, int] | None = None) -> MatchResult:
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    checks: list[Check] = []
    low = (text or "").lower()

    # hard rejections (owner said "never")
    if ex.model and any(_norm(m) == _norm(ex.model) for m in c.excluded_models):
        return MatchResult(None, 0.0, [], f"Excluded model: {ex.model}")
    for kw in c.exclude_keywords:
        if kw.lower() in low:
            return MatchResult(None, 0.0, [], f"Contains excluded keyword: {kw}")
    if c.seller_types != "both" and ex.seller_type in ("dealer", "private") and ex.seller_type != c.seller_types:
        return MatchResult(None, 0.0, [], f"Seller type is {ex.seller_type}")
    if c.budget_max is not None and ex.asking_price is not None and ex.asking_price > c.budget_max:
        return MatchResult(None, 0.0, [], f"Asking {_fmt(ex.asking_price)} is above budget {_fmt(c.budget_max)}")

    def add(name, status, note, key):
        p = w[key]
        checks.append(Check(name, status, p if status == "match" else 0, 0 if status == "unknown" else p, note))

    if c.makes or c.models:
        if c.models:
            if ex.model is None:
                add("Vehicle", "unknown", "Model not identified", "vehicle")
            elif any(_norm(m) == _norm(ex.model) for m in c.models):
                add("Vehicle", "match", f"{ex.make or ''} {ex.model}".strip(), "vehicle")
            else:
                return MatchResult(None, 0.0, [], f"{ex.model} is not a wanted model")
        else:
            if ex.make is None:
                add("Vehicle", "unknown", "Make not identified", "vehicle")
            elif any(_norm(m) == _norm(ex.make) for m in c.makes):
                add("Vehicle", "match", ex.make, "vehicle")
            else:
                return MatchResult(None, 0.0, [], f"{ex.make} is not a wanted make")

    if c.year_min is not None or c.year_max is not None:
        if ex.year is None:
            add("Year", "unknown", "Year not stated", "year")
        elif (c.year_min or 0) <= ex.year <= (c.year_max or 9999):
            add("Year", "match", str(ex.year), "year")
        else:
            add("Year", "mismatch", f"{ex.year} outside {c.year_min or '…'}–{c.year_max or '…'}", "year")

    if c.budget_min is not None or c.budget_max is not None:
        if ex.asking_price is None:
            add("Budget", "unknown", "Price not stated", "budget")
        elif ex.asking_price >= (c.budget_min or 0):
            add("Budget", "match", _fmt(ex.asking_price) + (" (assumed millions)" if ex.confidence.get("asking_price") == "assumed" else ""), "budget")
        else:
            add("Budget", "mismatch", f"{_fmt(ex.asking_price)} below minimum {_fmt(c.budget_min)}", "budget")

    if c.locations:
        if ex.location is None:
            add("Location", "unknown", "Location not stated", "location")
        elif any(loc.lower() in ex.location.lower() for loc in c.locations):
            add("Location", "match", ex.location, "location")
        else:
            add("Location", "mismatch", ex.location, "location")

    if c.conditions:
        wanted = {_norm(x) for x in c.conditions}
        if ex.condition is None:
            add("Condition", "unknown", "Condition not stated", "condition")
        elif _norm(ex.condition) in wanted:
            add("Condition", "match", f"{ex.condition.replace('_', ' ')} (seller's claim)", "condition")
        else:
            add("Condition", "mismatch", ex.condition.replace("_", " "), "condition")

    if c.transmissions:
        if ex.transmission is None:
            add("Transmission", "unknown", "Not stated", "transmission")
        elif ex.transmission in c.transmissions:
            add("Transmission", "match", ex.transmission, "transmission")
        else:
            add("Transmission", "mismatch", ex.transmission, "transmission")

    if c.include_keywords:
        hit = [k for k in c.include_keywords if k.lower() in low]
        add("Keywords", "match" if hit else "mismatch", ", ".join(hit) or "none present", "keywords")

    total_possible = sum(w_ for w_ in (w[_key(ch.criterion)] for ch in checks))
    known_possible = sum(ch.possible for ch in checks)
    if known_possible == 0:
        return MatchResult(None, 0.0, checks)
    score = round(100 * sum(ch.points for ch in checks) / known_possible)
    return MatchResult(score, known_possible / total_possible, checks)


def _key(criterion: str) -> str:
    return {"Vehicle": "vehicle", "Year": "year", "Budget": "budget", "Location": "location",
            "Condition": "condition", "Transmission": "transmission", "Keywords": "keywords"}[criterion]
