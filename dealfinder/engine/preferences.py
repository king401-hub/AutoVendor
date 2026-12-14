# Copied from the AutoVendor engine. Keep in step with services/local-engine.
"""Owner vehicle preferences: validated, persisted locally."""
from __future__ import annotations

from dataclasses import dataclass, field


_TRANSMISSIONS = {"automatic", "manual"}
_SELLERS = {"dealer", "private", "both"}


class ValidationError(ValueError):
    pass


@dataclass
class Criteria:
    makes: list[str] = field(default_factory=list)
    models: list[str] = field(default_factory=list)
    excluded_models: list[str] = field(default_factory=list)
    year_min: int | None = None
    year_max: int | None = None
    budget_min: int | None = None          # NGN
    budget_max: int | None = None          # NGN
    locations: list[str] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    transmissions: list[str] = field(default_factory=list)
    fuels: list[str] = field(default_factory=list)
    mileage_max_km: int | None = None
    include_keywords: list[str] = field(default_factory=list)
    exclude_keywords: list[str] = field(default_factory=list)
    seller_types: str = "both"

    def validate(self) -> None:
        for lo, hi, label in ((self.year_min, self.year_max, "year"),
                              (self.budget_min, self.budget_max, "budget")):
            if lo is not None and hi is not None and lo > hi:
                raise ValidationError(f"{label} minimum is greater than maximum")
        for v, label in ((self.year_min, "year_min"), (self.year_max, "year_max")):
            if v is not None and not 1950 <= v <= 2100:
                raise ValidationError(f"{label} out of range")
        for v, label in ((self.budget_min, "budget_min"), (self.budget_max, "budget_max"),
                         (self.mileage_max_km, "mileage_max_km")):
            if v is not None and v < 0:
                raise ValidationError(f"{label} cannot be negative")
        if self.seller_types not in _SELLERS:
            raise ValidationError("seller_types must be dealer, private or both")
        bad = [t for t in self.transmissions if t not in _TRANSMISSIONS]
        if bad:
            raise ValidationError(f"unknown transmission: {bad}")
        overlap = {m.lower() for m in self.models} & {m.lower() for m in self.excluded_models}
        if overlap:
            raise ValidationError(f"model both wanted and excluded: {sorted(overlap)}")


def _clean(c: Criteria) -> Criteria:
    for name in ("makes", "models", "excluded_models", "locations", "conditions",
                 "transmissions", "fuels", "include_keywords", "exclude_keywords"):
        vals = [v.strip() for v in getattr(c, name) if v and v.strip()]
        setattr(c, name, list(dict.fromkeys(vals)))
    return c
