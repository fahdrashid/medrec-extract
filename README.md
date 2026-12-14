# medrec-extract

Pulls medication entries out of medical-record PDFs, including scanned pages, and shows where each
one came from. Every entry carries its page number and the exact supporting text, and anything the
software cannot verify goes to a human review list instead of into the output as fact.

This is a small demo built on **synthetic records only**. It contains no real patient data.

## What it does

For each PDF page it makes one Claude call with the page image (plus the text layer when the page
has one) and gets back structured entries:

| field | rule |
|---|---|
| name, dose, frequency, prescriber | copied exactly as written on the page |
| start_date | YYYY-MM-DD, or null if the page does not state it |
| status | active, discontinued or unclear |
| quote | the verbatim text that supports the entry |
| page | set by the code, never by the model, so it cannot be invented |

Then, without the model:

1. **Grounding.** The quote must be found in the page's text layer, and each extracted value must
   sit inside its own quote. A quote that is not on the page is never auto-accepted.
2. **Review routing.** Entries go to review when grounding fails, the model reports medium or low
   confidence, the status is unclear, or the page is a scan with no text layer to check against.
3. **Scoring.** Precision and recall per field against hand-written gold labels, with a list of
   every miss. No blended score.
4. **Cost.** Dollars per case from the token counts the API returns.

A page that fails (refusal, cut-off output, invalid JSON) is reported by number and the run exits
non-zero. It is never skipped silently.

## Results on the synthetic set

Run on 2026-12-14 with `claude-opus-5-5`, effort `medium`. Three cases, six pages, 14 medications.

| case | pages | medications found | field errors | auto-accepted | sent to review | cost |
|---|---|---|---|---|---|---|
| typed medication list | 1 | 4 of 4 | 0 | 4 | 0 | $0.027 |
| narrative chart, 3 pages | 3 | 5 of 5 | 0 | 5 | 0 | $0.062 |
| degraded scan, no text layer | 2 | 5 of 5 | 0 | 0 | 5 | $0.045 |

Total $0.133, or $0.044 per case. Raw output is in `sample_output/`.

**How to read this.** The set is small, clean and written by the same person who wrote the
extractor. A perfect score on 14 synthetic medications shows the pipeline works end to end. It says
nothing about accuracy on real records, which have handwriting, faxed pages, tables, abbreviations
and conflicting entries. The scoring harness is the part that carries over: point it at labeled real
records and it reports where the extractor fails.

The records include traps that must not be extracted: allergies, a drug the patient declined, a
drug from family history, and a page with no medications. None were extracted. A discontinued drug
had to be reported as discontinued, and was.

## Known limits

- Scanned pages cannot be grounded, because there is no text layer to check the quote against. All
  of them go to review. An OCR pass would let most be checked automatically.
- Each page is read alone. A medication whose details are split across two pages is reported
  twice, once per page, with nulls where that page is silent. There is no cross-page merge.
- Grounding is exact text match after whitespace and case are normalized. It does not catch a
  correct quote attached to the wrong medication on the same line.
- No access control, audit log or encryption. Do not run it on real patient records as is.

## Run it

Needs Python 3.10+, poppler (`pdftoppm`, `pdftotext`, `pdfinfo`) and an Anthropic API key.

```
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/make_synthetic.py data      # rebuild the PDFs and gold labels
.venv/bin/python -m pytest -q                        # 22 offline tests, no API key needed
export ANTHROPIC_API_KEY=...
PYTHONPATH=src .venv/bin/python -m medrec.cli data/*.pdf
```

Output goes to `out/<case>.json` and `out/<case>.csv`. A PDF with a `<name>.gold.json` beside it is
scored. `MEDREC_MODEL` and `MEDREC_EFFORT` change the model and effort; add the model's price to
`src/medrec/cost.py` first.

## Layout

```
src/medrec/render.py    PDF -> page images and text layer
src/medrec/extract.py   the Claude call and the prompt
src/medrec/ground.py    quote checks and review routing
src/medrec/score.py     per-field precision and recall
src/medrec/cost.py      tokens -> dollars
scripts/make_synthetic.py   the three test records and their gold labels
tests/                  offline tests with a fake client
```
