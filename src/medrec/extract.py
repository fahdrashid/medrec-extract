"""One Claude call per page: page image (+ text layer when present) -> PageExtraction."""
import base64
import json
import os
from typing import List, Tuple

import anthropic

from .cost import Usage
from .ground import check
from .render import Page
from .schema import PageExtraction, ReviewedMention

MODEL = os.environ.get("MEDREC_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("MEDREC_EFFORT", "medium")

SYSTEM = """You extract medication entries from one page of a medical record for a human reviewer.

Report every medication the page says the patient takes, took, or was prescribed. Do not report
allergies, drugs that were only considered or declined, or drugs named in family history.

For each entry copy the name, dose, frequency and prescriber exactly as written on the page. Give
the start date as YYYY-MM-DD. Use null for anything this page does not state: never infer a value
from general medical knowledge or from what is typical for the drug. Mark a medication
discontinued only when the page says so.

quote must be one continuous run of text copied verbatim from the page that contains the name and
as many of the other fields as possible. It is checked by software against the page, so do not
paraphrase, reorder or correct it.

confidence is high only when the text is clearly legible and unambiguous. Use medium or low for
smudged, handwritten, cut off or conflicting text. A page with no medications returns an empty list."""

SCHEMA = PageExtraction.model_json_schema()


def _strict(schema: dict) -> dict:
    """Structured outputs need additionalProperties: false on every object."""
    if schema.get("type") == "object":
        schema["additionalProperties"] = False
    for value in schema.values():
        if isinstance(value, dict):
            _strict(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    _strict(item)
    return schema


_strict(SCHEMA)


class PageRefused(Exception):
    pass


def extract_page(client: anthropic.Anthropic, page: Page, usage: Usage) -> List[ReviewedMention]:
    content = [{
        "type": "image",
        "source": {"type": "base64", "media_type": "image/png",
                   "data": base64.standard_b64encode(page.png).decode("ascii")},
    }]
    if page.text:
        content.append({"type": "text", "text": f"Text layer of this page:\n<page_text>\n{page.text}\n</page_text>"})
    else:
        content.append({"type": "text", "text": "This page is a scan with no text layer. Read it from the image."})

    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": content}],
    )
    usage.add(response.usage.input_tokens, response.usage.output_tokens)

    if response.stop_reason == "refusal":
        raise PageRefused(f"page {page.number}: model declined")
    if response.stop_reason == "max_tokens":
        raise RuntimeError(f"page {page.number}: output was cut off at max_tokens")

    text = next(b.text for b in response.content if b.type == "text")
    parsed = PageExtraction.model_validate(json.loads(text))
    return [check(m, page.number, page.text) for m in parsed.medications]


def extract_case(client: anthropic.Anthropic, pages: List[Page]) -> Tuple[List[ReviewedMention], Usage, List[int]]:
    """Returns (mentions, usage, pages that failed). A failed page is reported, never skipped silently."""
    usage, mentions, failed = Usage(), [], []
    for page in pages:
        try:
            mentions.extend(extract_page(client, page, usage))
        except (PageRefused, anthropic.BadRequestError, ValueError) as err:
            print(f"  page {page.number} FAILED: {err}")
            failed.append(page.number)
    return mentions, usage, failed
