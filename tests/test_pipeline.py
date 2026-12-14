"""Offline tests: no API key needed. The Claude client is replaced by a fake."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from medrec.cost import Usage
from medrec.extract import SCHEMA, PageRefused, extract_case, extract_page
from medrec.ground import check, split
from medrec.render import Page, load_pages
from medrec.schema import MedicationMention
from medrec.score import errors, score

ROOT = Path(__file__).parent.parent
PAGE_TEXT = "Lisinopril 10 mg, once daily. Started 2024-01-15. Prescriber: Dr. Elena Park\nAllergies: Penicillin"


def mention(**over):
    base = dict(name="Lisinopril", dose="10 mg", frequency="once daily", start_date="2024-01-15",
                prescriber="Dr. Elena Park", status="active", confidence="high",
                quote="Lisinopril 10 mg, once daily. Started 2024-01-15. Prescriber: Dr. Elena Park")
    return MedicationMention(**{**base, **over})


class FakeClient:
    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, str):                       # a stop_reason with no content
            return SimpleNamespace(stop_reason=reply, content=[], usage=SimpleNamespace(input_tokens=5, output_tokens=0))
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="thinking", thinking=""),
                     SimpleNamespace(type="text", text=json.dumps({"medications": [m.model_dump() for m in reply]}))],
            usage=SimpleNamespace(input_tokens=1000, output_tokens=200))


# grounding
def test_verbatim_quote_is_verified_and_auto_accepted():
    m = check(mention(), 1, PAGE_TEXT)
    assert m.grounding == "verified" and not m.needs_review and m.page == 1


def test_quote_survives_whitespace_and_case_differences():
    m = check(mention(quote="lisinopril 10 mg,  once daily.\nStarted 2024-01-15. Prescriber: Dr. Elena Park"), 1, PAGE_TEXT)
    assert m.grounding == "verified"


def test_invented_quote_goes_to_review():
    m = check(mention(name="Warfarin", quote="Warfarin 5 mg daily"), 1, PAGE_TEXT)
    assert m.grounding == "quote_not_found" and m.needs_review


def test_value_missing_from_its_own_quote_goes_to_review():
    m = check(mention(dose="20 mg"), 1, PAGE_TEXT)
    assert m.grounding == "verified" and m.needs_review
    assert "dose is not inside the supporting quote" in m.review_reasons


def test_scanned_page_is_never_auto_accepted():
    m = check(mention(), 3, "")
    assert m.grounding == "no_text_layer" and m.needs_review


def test_low_confidence_goes_to_review():
    assert check(mention(confidence="medium"), 1, PAGE_TEXT).needs_review


def test_split_keeps_every_mention():
    a, b = check(mention(), 1, PAGE_TEXT), check(mention(name="X", quote="X"), 1, PAGE_TEXT)
    ok, review = split([a, b])
    assert ok == [a] and review == [b]


# extraction call
def page(n=1, text=PAGE_TEXT):
    return Page(number=n, png=b"\x89PNG fake", text=text)


def test_request_sends_image_and_schema_and_page_comes_from_code():
    client, usage = FakeClient([mention()]), Usage()
    out = extract_page(client, page(n=4), usage)
    req = client.requests[0]
    assert req["messages"][0]["content"][0]["type"] == "image"
    assert req["output_config"]["format"] == {"type": "json_schema", "schema": SCHEMA}
    assert "page" not in SCHEMA["$defs"]["MedicationMention"]["properties"]
    assert out[0].page == 4 and (usage.input_tokens, usage.output_tokens, usage.calls) == (1000, 200, 1)


def test_every_object_in_schema_is_closed():
    assert SCHEMA["additionalProperties"] is False
    assert SCHEMA["$defs"]["MedicationMention"]["additionalProperties"] is False


def test_refusal_raises_instead_of_returning_empty():
    with pytest.raises(PageRefused):
        extract_page(FakeClient("refusal"), page(), Usage())


def test_truncated_output_raises():
    with pytest.raises(RuntimeError):
        extract_page(FakeClient("max_tokens"), page(), Usage())


def test_failed_page_is_reported_and_other_pages_still_run():
    client = FakeClient([mention()], "refusal", [])
    mentions, usage, failed = extract_case(client, [page(1), page(2), page(3)])
    assert failed == [2] and len(mentions) == 1 and usage.calls == 3


# scoring
GOLD = [dict(page=1, name="Lisinopril", dose="10 mg", frequency="once daily", start_date="2024-01-15",
             prescriber="Dr. Elena Park", status="active"),
        dict(page=2, name="Ibuprofen", dose="600 mg", frequency="every 8 hours", start_date=None,
             prescriber=None, status="discontinued")]


def test_perfect_prediction_scores_100():
    s = score([dict(g) for g in GOLD], GOLD)
    assert all(c["precision"] == 1 and c["recall"] == 1 for c in s.values())
    assert errors([dict(g) for g in GOLD], GOLD) == []


def test_spacing_and_case_do_not_count_as_errors():
    pred = [dict(GOLD[0], dose="10MG", name="lisinopril"), dict(GOLD[1])]
    assert score(pred, GOLD)["dose"]["tp"] == 2


def test_missed_medication_costs_recall_on_every_field():
    s = score([dict(GOLD[0])], GOLD)
    assert s["medication"]["fn"] == 1 and s["medication"]["recall"] == 0.5
    assert s["dose"]["fn"] == 1 and s["status"]["fn"] == 1


def test_invented_value_costs_precision():
    pred = [dict(GOLD[0]), dict(GOLD[1], start_date="2026-01-27")]
    s = score(pred, GOLD)
    assert s["start_date"]["fp"] == 1 and s["start_date"]["precision"] == 0.5
    assert any("start_date" in line for line in errors(pred, GOLD))


def test_same_drug_on_another_page_is_a_different_mention():
    s = score([dict(GOLD[0], page=2)], [GOLD[0]])
    assert s["medication"] == {**s["medication"], "tp": 0, "fp": 1, "fn": 1}


def test_wrong_value_is_both_a_false_positive_and_a_miss():
    s = score([dict(GOLD[0], dose="20 mg")], [GOLD[0]])
    assert (s["dose"]["tp"], s["dose"]["fp"], s["dose"]["fn"]) == (0, 1, 1)


# cost
def test_cost_uses_per_million_prices():
    u = Usage()
    u.add(1_000_000, 100_000)
    assert u.dollars("claude-opus-5-5") == pytest.approx(4.00 + 2.00)
    with pytest.raises(KeyError):
        u.dollars("some-unknown-model")


# synthetic data
@pytest.fixture(scope="session")
def data(tmp_path_factory):
    out = tmp_path_factory.mktemp("data")
    subprocess.run([sys.executable, str(ROOT / "scripts/make_synthetic.py"), str(out)], check=True)
    return out


def test_typed_cases_have_a_text_layer_and_the_scan_does_not(data):
    assert all(p.text for p in load_pages(data / "case_a_typed_list.pdf"))
    scan = load_pages(data / "case_c_scanned.pdf")
    assert len(scan) == 2 and all(p.text == "" and p.png[:4] == b"\x89PNG" for p in scan)


def test_gold_for_typed_cases_is_on_the_stated_page(data):
    from medrec.ground import squash
    for case in ("case_a_typed_list", "case_b_narrative_chart"):
        pages = {p.number: squash(p.text) for p in load_pages(data / f"{case}.pdf")}
        for row in json.loads((data / f"{case}.gold.json").read_text()):
            for field in ("name", "dose", "frequency", "prescriber", "start_date"):
                if row[field]:
                    assert squash(row[field]) in pages[row["page"]], (case, row["name"], field)


def test_gold_never_lists_the_traps(data):
    names = {r["name"] for c in ("case_a_typed_list", "case_b_narrative_chart", "case_c_scanned")
             for r in json.loads((data / f"{c}.gold.json").read_text())}
    assert not names & {"Penicillin", "Codeine", "Amoxicillin", "Warfarin", "Rosuvastatin", "Morphine", "Latex"}
