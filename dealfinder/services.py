"""Turns advert text into deals for one user: extract, fold reposts, flag duplicates, match."""
import hashlib
from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from .engine.chat import parse_chat_text
from .engine.dedupe import find_duplicate
from .engine.extraction import extract
from .engine.matching import match
from .engine.preferences import Criteria
from .models import Deal, Search

PASTED = "Pasted adverts"
MAX_MESSAGES = 2000
MAX_ADVERT_CHARS = 20000


@dataclass
class Summary:
    read: int = 0
    added: int = 0
    reposts: int = 0
    already: int = 0
    not_adverts: int = 0
    matches: int = 0


def criteria_for(search):
    def split(value):
        return [v.strip() for v in value.split(",") if v.strip()]

    return Criteria(
        models=split(search.models_wanted), locations=split(search.locations),
        year_min=search.year_min, year_max=search.year_max,
        budget_min=search.budget_min, budget_max=search.budget_max,
        transmissions=[search.transmission] if search.transmission else [],
    )


def _best_match(ex, text, searches):
    best, best_search = None, None
    for search in searches:
        result = match(ex, criteria_for(search), text)
        if result.rejected_reason or result.score is None:
            continue
        if best is None or result.score > best.score:
            best, best_search = result, search
    return best, best_search


def rescore(user):
    """Scores every stored deal again, after the user's searches change."""
    searches = list(Search.objects.filter(user=user))
    for deal in Deal.objects.filter(user=user):
        best, search = _best_match(extract(deal.text), deal.text, searches)
        deal.search = search
        deal.score = best.score if best else None
        deal.coverage = best.coverage if best else None
        deal.save(update_fields=["search", "score", "coverage"])


@transaction.atomic
def add_messages(user, messages):
    """messages: (group, sender or None, posted_at or None, text)."""
    s = Summary()
    searches = list(Search.objects.filter(user=user))
    for group, sender, posted_at, text in messages:
        text = text.strip()[:MAX_ADVERT_CHARS]
        if not text:
            continue
        s.read += 1
        ex = extract(text)
        if ex.kind != "offer":
            s.not_adverts += 1
            continue
        key = f"{group}|{sender}|{posted_at}|{text}"
        content_hash = hashlib.sha256(key.encode("utf-8")).hexdigest()
        if Deal.objects.filter(user=user, content_hash=content_hash).exists():
            s.already += 1
            continue
        earlier = list(
            Deal.objects.filter(user=user, group=group).order_by("created_at", "id")
            .values("id", "make", "model", "year", "asking_price", "text", "sender")
        )
        for row in earlier:
            row["sender_display"] = row["sender"]
        dup = find_duplicate(earlier, ex, text, sender)
        if dup.kind == "same_listing":
            deal = Deal.objects.get(pk=dup.listing_id)
            if deal.text == text:
                s.already += 1
                continue
            deal.repost_count += 1
            if ex.asking_price is not None:
                deal.asking_price = ex.asking_price
                deal.price_assumed = ex.confidence.get("asking_price") == "assumed"
            deal.save()
            s.reposts += 1
            continue
        best, search = _best_match(ex, text, searches)
        deal = Deal.objects.create(
            user=user, text=text, group=group, sender=sender, content_hash=content_hash,
            posted_at=timezone.make_aware(posted_at) if posted_at else None,
            make=ex.make, model=ex.model, year=ex.year, asking_price=ex.asking_price,
            price_assumed=ex.confidence.get("asking_price") == "assumed",
            condition=ex.condition, mileage_text=ex.mileage_text, transmission=ex.transmission,
            location=ex.location, seller_contact=ex.seller_contact, claims=ex.claims, warnings=ex.warnings,
            search=search, score=best.score if best else None, coverage=best.coverage if best else None,
            duplicate_of_id=dup.listing_id if dup.kind == "possible_dup" else None,
        )
        s.added += 1
        s.matches += deal.is_match
    return s


def messages_from_text(text, group=PASTED):
    """A pasted or uploaded text is either an exported chat or a single advert."""
    chat = parse_chat_text(text)
    if len(chat) >= 2 or (chat and group != PASTED):
        return [(group, m.sender, m.timestamp, m.text) for m in chat[-MAX_MESSAGES:]]
    return [(group, None, None, text)]
