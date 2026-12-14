"""Output schema. The model fills MedicationMention; code adds page and review flags."""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class MedicationMention(BaseModel):
    name: str = Field(description="Drug name exactly as written on the page.")
    dose: Optional[str] = Field(description="Dose as written, e.g. '10 mg'. null if not stated.")
    frequency: Optional[str] = Field(description="Frequency as written, e.g. 'BID'. null if not stated.")
    start_date: Optional[str] = Field(description="Start date as YYYY-MM-DD. null if not stated on this page.")
    prescriber: Optional[str] = Field(description="Prescriber as written. null if not stated on this page.")
    status: Literal["active", "discontinued", "unclear"]
    quote: str = Field(description="The exact text from the page that supports this entry, copied verbatim.")
    confidence: Literal["high", "medium", "low"]


class PageExtraction(BaseModel):
    medications: List[MedicationMention]


class ReviewedMention(MedicationMention):
    """A mention plus what the pipeline (not the model) knows about it."""
    page: int
    grounding: Literal["verified", "quote_not_found", "no_text_layer"]
    needs_review: bool
    review_reasons: List[str]
