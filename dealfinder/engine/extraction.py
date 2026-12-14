# Copied from the AutoVendor engine. Keep in step with services/local-engine.
"""Deterministic vehicle extraction from informal Nigerian car-market text.

Rules, not AI: price math, year handling and claim detection must be
reproducible. AI (see ai.py) may add language understanding on top, but its
output is validated against the same Extraction schema.

Principles (from the product spec):
  * Unknown stays None. Never invent price, year, mileage or location.
  * Seller claims (accident free, first body, duty paid...) are claims, not facts.
  * A bare price like "going for 7.550" is ASSUMED to be millions of naira and
    is labelled as assumed so the UI can show it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_YEAR = 2027

# make -> model names. Extendable; deliberately excludes words that are common
# English ("fit", "edge", "soul", "accent", "escape") to avoid false matches.
MODELS: dict[str, list[str]] = {
    "Toyota": ["camry", "corolla", "avalon", "sienna", "grand highlander", "highlander",
               "rav4", "venza", "tacoma", "tundra", "matrix", "land cruiser", "prado",
               "4runner", "sequoia", "yaris", "hilux"],
    "Lexus": ["rx350", "rx330", "rx300", "rx450", "es350", "es330", "gx460", "gx470",
              "lx570", "ls460", "is250"],
    "Honda": ["accord", "civic", "pilot", "cr-v", "odyssey", "hr-v"],
    "Hyundai": ["santa fe", "sonata", "elantra", "tucson", "veloster", "palisade", "kona"],
    "Kia": ["sorento", "sportage", "optima"],
    "Mercedes-Benz": ["gl450", "gle350", "glk350", "glc300", "c300", "e350", "ml350"],
    "BMW": ["x5", "x6", "x3"],
    "Ford": ["explorer", "fusion", "f150"],
    "Fiat": ["500x"],
    "Nissan": ["altima", "rogue", "pathfinder", "murano", "sentra"],
    "Chevrolet": ["equinox", "traverse", "camaro"],
    "Volkswagen": ["passat", "jetta", "tiguan"],
    "Land Rover": ["range rover", "evoque", "velar"],
    "Mazda": ["cx-5", "cx-9"],
    "Acura": ["mdx"],
    "Jeep": ["grand cherokee", "wrangler"],
}
MAKE_ALIASES = {"mercedes": "Mercedes-Benz", "benz": "Mercedes-Benz", "vw": "Volkswagen"}
_TRIMS = r"(le|xle|se|xse|ex|exl|lx|limited|premium|sport|platinum|luxury)"


def _flex(name: str) -> str:
    """'santa fe' / 'rx350' / 'cr-v' -> tolerant regex (spaces, hyphens optional)."""
    s = re.escape(name).replace(r"\ ", r"[\s\-]*").replace(r"\-", r"[\s\-]*")
    return re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", lambda _m: r"[\s\-]*", s)


_MODEL_RX = sorted(
    ((make, model, re.compile(rf"(?<![a-z0-9]){_flex(model)}(?![a-z0-9])", re.I))
     for make, models in MODELS.items() for model in models),
    key=lambda t: -len(t[1]),
)
_MAKE_RX = [(make, re.compile(rf"(?<![a-z0-9]){_flex(make.lower())}(?![a-z0-9])", re.I)) for make in MODELS] + \
           [(make, re.compile(rf"(?<![a-z0-9]){alias}(?![a-z0-9])", re.I)) for alias, make in MAKE_ALIASES.items()]

_PHONE = re.compile(r"(?<!\d)(?:\+?234|0)[\s\-]?[789]\d{2}[\s\-]?\d{3}[\s\-]?\d{4}(?!\d)|\+\d[\d\s\-]{8,}\d")
_MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
_NUM = r"\d[\d,]*(?:\.\s?\d+)?"

_SETTLE_A = re.compile(rf"(?:settle(?:ment)?|discount)\s*[:\-]?\s*(?:₦|n)?\s*({_NUM})\s*(k|m)?\b", re.I)
_SETTLE_B = re.compile(rf"({_NUM})\s*(k|m)\s*(?:settle(?:ment)?)", re.I)
_MILEAGE_A = re.compile(r"(?:mileage|milage|odo(?:meter)?)\s*[:\-]?\s*(\d[\d,\.]*\s*k?\s*(?:km|kms|miles|mi)?)", re.I)
_MILEAGE_B = re.compile(r"(\d[\d,\.]*\s*k?)\s*(?:km|kms|miles)\b", re.I)

_PRICE_CUR = re.compile(rf"(?:₦|ngn\s?|#\s?)\s*({_NUM})\s*(m|million|k)?\b", re.I)
_PRICE_N = re.compile(rf"(?<![A-Za-z])N\s?({_NUM})\s*(m|million|k)?\b")
_PRICE_UNIT = re.compile(rf"({_NUM})\s*(m|mil|million)\b", re.I)
_PRICE_CUE = re.compile(
    rf"(?:going\s*for|going\s*at|selling\s*(?:for|at)|asking(?:\s*for)?|price|sale\s*for|@|now)\s*[:\-]?\s*"
    rf"({_NUM})(?!\d|\.\s?\d)\s*(mil|million|m|k)?(?![A-Za-z\d])",
    re.I)

_WANTED = re.compile(
    r"\b(?:i|we)\s+(?:urgently\s+)?(?:need|want)\b|\bwanted\b|\blooking\s+for\b|"
    r"\b(?:who|anyone|any\s*one)\s+(?:has|have|got)\b|\burgently\s+needed\b|\bi\s+urgently\s+needed\b|"
    r"\bin\s+need\s+of\b|\bneeded\b", re.I)
_MONEY_NEEDED = re.compile(r"money\s+(?:is\s+)?(?:urgently\s+)?needed|owner\s+needs\s+money", re.I)
_OFFER_CUE = re.compile(
    r"\b(?:going\s*for|for\s*sale|asking|available|in\s*stock|car\s*with\s*me)\b|"
    r"\bprice\s*[:\-]?\s*(?:₦|#|n\s?)?\d", re.I)

_CLAIMS = [
    ("accident free", r"accident[\s\-]*free|no\s+accident"),
    ("partly first body", r"partly\s+(?:first|1st)\s+body"),
    ("first body", r"(?<!partly )(?:first|1st)\s+body"),
    ("duty paid", r"duty\s+(?:very\s+well\s+)?paid|custom(?:s)?\s+duty[^.\n]{0,25}paid"),
    ("registered", r"(?<!un)registered"),
    ("negotiable", r"negotiable"),
    ("untampered engine/gear", r"untampered"),
    ("full option", r"full\s+option"),
    ("no Nigerian paint", r"no\s+(?:single\s+)?nigeria(?:n)?\s+paint"),
]
_WARNINGS = [
    ("Seller uses urgency wording (may be genuine; verify)", r"urgent|must\s+go|need\s+to\s+sell|distress|money\s+(?:is\s+)?needed|needs\s+money"),
    ("Price-hype wording; compare with similar listings", r"awoof|cheapest|give\s*away"),
    ("Mentions auction/salvage; check history", r"\bsalvage\b|\bauction\b"),
    ("Mentions flood; check history", r"(?<!no\s)(?<!not\s)\bflood(?:ed)?\b"),
]


@dataclass
class Extraction:
    kind: str = "other"                    # offer | wanted | promo | other
    make: str | None = None
    model: str | None = None
    trim: str | None = None
    year: int | None = None
    asking_price: int | None = None
    currency: str | None = None
    condition: str | None = None           # foreign_used | nigerian_used | brand_new
    mileage_text: str | None = None
    transmission: str | None = None
    fuel: str | None = None
    engine: str | None = None
    location: str | None = None
    seller_type: str = "unknown"
    seller_contact: str | None = None
    settlement: int | None = None          # stated negotiation margin, not the price
    claims: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    confidence: dict[str, str] = field(default_factory=dict)   # field -> stated|inferred|assumed
    overall_confidence: str = "low"        # high | medium | low


def _to_amount(num: str, unit: str | None) -> tuple[int, str] | None:
    """Return (naira, basis) where basis is 'stated' or 'assumed'. None if implausible."""
    try:
        v = float(num.replace(",", "").replace(" ", ""))
    except ValueError:
        return None
    u = (unit or "").lower()
    if u in ("m", "mil", "million"):
        amt, basis = v * 1_000_000, "stated"
    elif u == "k":
        amt, basis = v * 1_000, "stated"
    elif 1 <= v < 1000:
        amt, basis = v * 1_000_000, "assumed"        # "going for 7.550" -> millions
    elif v >= 100_000:
        amt, basis = v, "stated"
    else:
        return None                                  # e.g. a year or "5000": ambiguous
    amt = round(amt)
    return (amt, basis) if 300_000 <= amt <= 1_000_000_000 else None


def _settle_amount(num: str, unit: str | None) -> int | None:
    try:
        v = float(num.replace(",", "").replace(" ", ""))
    except ValueError:
        return None
    u = (unit or "").lower()
    if u == "m":
        return round(v * 1_000_000)
    if u == "k" or v < 1000:        # "settlement 200" is read as 200k
        return round(v * 1_000)
    return round(v)


def _clean(text: str) -> str:
    return re.sub(r"[ \t  ]+", " ", text)


def _find_vehicle(t: str) -> tuple[str | None, str | None, str | None, list[str]]:
    warns: list[str] = []
    make = model = trim = None
    explicit = next((m for m, rx in _MAKE_RX if rx.search(t)), None)
    for mk, name, rx in _MODEL_RX:
        m = rx.search(t)
        if m:
            make, model = mk, name.upper() if re.search(r"\d", name) else name.title()
            tm = re.match(rf"\s+{_TRIMS}\b", t[m.end():], re.I)
            if tm:
                trim = tm.group(1).upper()
            break
    if explicit:
        if make and explicit != make:
            warns.append(f"Make '{explicit}' does not match model '{model}'")
        make = explicit
    return make, model, trim, warns


def _years(t: str) -> list[int]:
    out = []
    for m in re.finditer(r"(?<![\d.,])(19[89]\d|20[0-2]\d)(?![\d,]|\.\d)", t):
        y = int(m.group(1))
        if y > MAX_YEAR:
            continue
        before = t[max(0, m.start() - 16):m.start()].lower()
        after = t[m.end():m.end() + 12].lower().strip()
        if re.search(r"(cleared|arrived|landed|clearing|shipped|since)\s*(?:in\s*)?$", before) \
                or re.search(rf"{_MONTHS}\s*$", before) or re.match(_MONTHS, after):
            continue                                 # a date, not a model year
        out.append(y)
    return list(dict.fromkeys(out))


def extract(text: str) -> Extraction:
    ex = Extraction()
    raw = _clean(text or "")
    if not raw.strip():
        return ex

    phones = _PHONE.findall(raw)
    work = _PHONE.sub(" ", raw)
    if phones:
        ex.seller_contact = re.sub(r"[\s\-]", "", phones[0])
        ex.confidence["seller_contact"] = "stated"

    # settlement (negotiation margin) and mileage are removed before price parsing
    for rx in (_SETTLE_A, _SETTLE_B):
        m = rx.search(work)
        if m:
            ex.settlement = _settle_amount(m.group(1), m.group(2))
            work = work[:m.start()] + " " + work[m.end():]
            break
    for rx in (_MILEAGE_A, _MILEAGE_B):
        m = rx.search(work)
        if m:
            ex.mileage_text = m.group(1).strip()
            ex.confidence["mileage"] = "stated"
            work = work[:m.start()] + " " + work[m.end():]
            break

    low = work.lower()

    ex.make, ex.model, ex.trim, vw = _find_vehicle(work)
    ex.warnings += vw
    if ex.model and ex.make:
        ex.confidence["make"] = "inferred" if not any(rx.search(work) for m, rx in _MAKE_RX if m == ex.make) else "stated"
        ex.confidence["model"] = "stated"

    years = _years(work)
    if len(years) == 1:
        ex.year = years[0]
        ex.confidence["year"] = "stated"
    elif len(years) > 1:
        ex.warnings.append(f"Multiple years mentioned ({', '.join(map(str, years))}); year left unknown")

    # price
    cands: dict[int, str] = {}
    for rx in (_PRICE_CUR, _PRICE_N, _PRICE_UNIT, _PRICE_CUE):
        for m in rx.finditer(work):
            unit = m.group(2) if rx.groups >= 2 else None
            got = _to_amount(m.group(1), unit)
            if got and got[0] not in cands:
                cands[got[0]] = got[1]
            elif got and got[1] == "stated":
                cands[got[0]] = "stated"
    if len(cands) == 1:
        (ex.asking_price, basis), = cands.items()
        ex.currency = "NGN"
        ex.confidence["asking_price"] = basis
        if basis == "assumed":
            ex.warnings.append("Price had no unit; assumed millions of naira")
    elif len(cands) > 1:
        ex.warnings.append("Multiple different prices mentioned; price left unknown")

    # condition (claims by the seller, not verified)
    if re.search(r"\b(?:tokunbo|tokumbo|toks?|foreign[\s\-]*used)\b", low):
        ex.condition = "foreign_used"
    elif re.search(r"\bnig(?:erian|eria)?[\s\-]*used\b|\bnaija[\s\-]*used\b|\blocal[\s\-]*used\b", low):
        ex.condition = "nigerian_used"
    elif re.search(r"\bbrand[\s\-]*new\b", low):
        ex.condition = "brand_new"
    if ex.condition:
        ex.confidence["condition"] = "stated"

    if re.search(r"\bautomatic\b|\bauto\b", low):
        ex.transmission = "automatic"
    elif re.search(r"\bmanual\b", low):
        ex.transmission = "manual"
    m = re.search(r"\b(petrol|diesel|hybrid|electric)\b", low)
    if m:
        ex.fuel = m.group(1)
    m = re.search(r"\b(\d\.\d)\s?(l|t)\b|\bv(6|8)\b", low)
    if m:
        ex.engine = m.group(0).upper().replace(" ", "")

    # location (as stated; never guessed). Uses original line breaks.
    m = re.search(
        r"(?:location|loc|located\s+(?:at|in)|📍)\s*[:\-]?\s*([A-Za-z][A-Za-z \-']{1,28}?)"
        r"(?=\s*(?:[,.\n|\d]|price\b|going\b|call\b|contact\b|settle|$))",
        _PHONE.sub(" ", text or ""), re.I)
    if m:
        ex.location = m.group(1).strip().title()
        ex.confidence["location"] = "stated"

    if re.search(r"\bdealer", low):
        ex.seller_type = "dealer"

    for label, pat in _CLAIMS:
        if re.search(pat, low):
            ex.claims.append(label)
    for label, pat in _WARNINGS:
        if re.search(pat, low):
            ex.warnings.append(label)

    # classification
    wanted_text = _MONEY_NEEDED.sub(" ", raw)
    vehicle = bool(ex.model or ex.make)
    if _WANTED.search(wanted_text) and not _OFFER_CUE.search(wanted_text):
        ex.kind = "wanted" if vehicle else "other"
    elif vehicle and (len(years) >= 3 or len(cands) >= 3):
        ex.kind = "promo"                       # multi-vehicle dealer list; not auto-extracted
        ex.warnings.append("Multi-vehicle post; open the original message to review each car")
        ex.year = ex.asking_price = ex.currency = None
        ex.confidence.pop("year", None)
        ex.confidence.pop("asking_price", None)
    elif vehicle and (ex.year or ex.asking_price):
        ex.kind = "offer"
    else:
        ex.kind = "other"

    if ex.kind == "offer":
        for fld, val in (("price", ex.asking_price), ("year", ex.year), ("mileage", ex.mileage_text),
                         ("location", ex.location), ("transmission", ex.transmission)):
            if val is None:
                ex.missing.append(fld)
        score = sum(x is not None for x in (ex.model, ex.year, ex.asking_price))
        ex.overall_confidence = {3: "high", 2: "medium"}.get(score, "low")
        if ex.confidence.get("asking_price") == "assumed" and ex.overall_confidence == "high":
            ex.overall_confidence = "medium"
    return ex
