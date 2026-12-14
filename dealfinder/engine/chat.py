# Copied from the AutoVendor engine. Keep in step with services/local-engine.
"""WhatsApp exported-chat parser (best effort; unreadable lines are counted, not guessed)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime


@dataclass
class Message:
    sender: str
    timestamp: datetime
    text: str


_LINE = re.compile(
    r"^‎?\[?(?P<d>\d{1,2})[/.](?P<m>\d{1,2})[/.](?P<y>\d{2,4}),?\s+"
    r"(?P<t>\d{1,2}:\d{2}(?::\d{2})?(?:\s?[APap][Mm])?)\]?\s*(?:-\s*)?(?P<rest>.*)$"
)
_MEDIA = re.compile(r"<Media omitted>|\(file attached\)|image omitted|video omitted", re.I)


def _parse_time(d: str, m: str, y: str, t: str, day_first: bool) -> datetime | None:
    year = int(y) + (2000 if len(y) == 2 else 0)
    a, b = int(d), int(m)
    day, month = (a, b) if day_first else (b, a)
    t = re.sub(r"\s+", "", t).upper()   # incl. U+202F before AM/PM in real exports
    for fmt in ("%H:%M:%S", "%H:%M", "%I:%M:%S%p", "%I:%M%p"):
        try:
            tm = datetime.strptime(t, fmt)
            return datetime(year, month, day, tm.hour, tm.minute, tm.second)
        except ValueError:
            continue
    return None


def detect_day_first(text: str) -> bool:
    """Infer dd/mm vs mm/dd from the data: a first field >12 means day-first,
    a second field >12 means month-first. If every date is ambiguous, assume
    day-first (Nigerian locale); the owner can override."""
    first_big = second_big = False
    for raw in text.splitlines():
        m = _LINE.match(raw)
        if m:
            first_big |= int(m["d"]) > 12
            second_big |= int(m["m"]) > 12
            if first_big != second_big:
                break
    if second_big and not first_big:
        return False
    return True


def parse_chat_text(text: str, day_first: bool | None = None) -> list[Message]:
    """day_first=None auto-detects from the data (see detect_day_first)."""
    if day_first is None:
        day_first = detect_day_first(text)
    msgs: list[dict] = []
    system = unparsed = 0
    for raw in text.splitlines():
        m = _LINE.match(raw)
        if m:
            when = _parse_time(m["d"], m["m"], m["y"], m["t"], day_first)
            rest = m["rest"]
            if when is None:
                unparsed += 1
                continue
            if ": " in rest:
                sender, body = rest.split(": ", 1)
                msgs.append({"when": when, "sender": sender.strip(), "body": body})
            else:
                system += 1          # e.g. "You joined", encryption notice
                msgs.append(None)
        elif msgs and msgs[-1] is not None:
            msgs[-1]["body"] += "\n" + raw
        elif raw.strip():
            unparsed += 1

    items = []
    for g in msgs:
        if g is None:
            continue
        body = g["body"].strip()
        if _MEDIA.fullmatch(body):
            body = ""
        elif "<Media omitted>" in body:
            body = body.replace("<Media omitted>", "").strip()
        items.append(Message(g["sender"], g["when"], body))
    return items
