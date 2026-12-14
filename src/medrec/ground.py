"""Grounding: an extracted fact is only trusted if its quote is really on the page."""
import re
from typing import List, Tuple

from .schema import MedicationMention, ReviewedMention


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


def squash(s: str) -> str:
    """Compare '10 mg' and '10mg' as equal."""
    return re.sub(r"\s+", "", s or "").lower()


def check(mention: MedicationMention, page: int, page_text: str) -> ReviewedMention:
    reasons: List[str] = []
    if not page_text:
        grounding = "no_text_layer"
        reasons.append("scanned page: quote cannot be checked against a text layer")
    elif norm(mention.quote) and norm(mention.quote) in norm(page_text):
        grounding = "verified"
    else:
        grounding = "quote_not_found"
        reasons.append("quote is not on the page")

    quote = squash(mention.quote)
    for field in ("name", "dose", "frequency", "prescriber"):
        value = getattr(mention, field)
        if value and squash(value) not in quote:
            reasons.append(f"{field} is not inside the supporting quote")
    if mention.confidence != "high":
        reasons.append(f"model confidence {mention.confidence}")
    if mention.status == "unclear":
        reasons.append("status unclear")

    return ReviewedMention(
        **mention.model_dump(), page=page, grounding=grounding,
        needs_review=bool(reasons), review_reasons=reasons,
    )


def split(mentions: List[ReviewedMention]) -> Tuple[List[ReviewedMention], List[ReviewedMention]]:
    """(auto-accepted, for human review). Quotes that are not on the page are never auto-accepted."""
    ok = [m for m in mentions if not m.needs_review]
    review = [m for m in mentions if m.needs_review]
    return ok, review
