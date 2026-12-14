"""python -m medrec.cli data/*.pdf   ->  out/<case>.json, out/<case>.csv, a score table and cost per case."""
import csv
import json
import sys
from pathlib import Path

import anthropic

from .extract import MODEL, extract_case
from .ground import split
from .render import load_pages
from .score import FIELDS, errors, score

COLUMNS = ["page", "name", "dose", "frequency", "start_date", "prescriber", "status",
           "confidence", "grounding", "needs_review", "review_reasons", "quote"]


def pct(x):
    return "  n/a" if x is None else f"{100 * x:4.0f}%"


def main(argv=None) -> int:
    pdfs = [Path(p) for p in (argv or sys.argv[1:])]
    if not pdfs:
        print(__doc__)
        return 2
    client = anthropic.Anthropic()
    out = Path("out")
    out.mkdir(exist_ok=True)
    total_cost, failed_any = 0.0, False

    for pdf in pdfs:
        pages = load_pages(pdf)
        print(f"\n{pdf.name}: {len(pages)} page(s), {sum(1 for p in pages if not p.text)} scanned")
        mentions, usage, failed = extract_case(client, pages)
        failed_any |= bool(failed)
        rows = [m.model_dump() for m in mentions]
        ok, review = split(mentions)
        cost = usage.dollars(MODEL)
        total_cost += cost

        (out / f"{pdf.stem}.json").write_text(json.dumps(
            {"file": pdf.name, "model": MODEL, "failed_pages": failed, "medications": rows,
             "usage": {"calls": usage.calls, "input_tokens": usage.input_tokens,
                       "output_tokens": usage.output_tokens, "usd": round(cost, 4)}}, indent=2) + "\n")
        with (out / f"{pdf.stem}.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            for r in rows:
                w.writerow({**{k: r[k] for k in COLUMNS}, "review_reasons": "; ".join(r["review_reasons"])})

        print(f"  {len(rows)} medication(s): {len(ok)} auto-accepted, {len(review)} for review"
              + (f", FAILED pages {failed}" if failed else ""))
        print(f"  cost: ${cost:.4f}  ({usage.input_tokens} in / {usage.output_tokens} out, {usage.calls} calls, {MODEL})")

        gold_path = pdf.parent / f"{pdf.stem}.gold.json"
        if gold_path.exists():
            gold = json.loads(gold_path.read_text())
            s = score(rows, gold)
            print(f"  {'field':<12}{'precision':>10}{'recall':>8}   tp/fp/fn")
            for field in ("medication",) + FIELDS:
                c = s[field]
                print(f"  {field:<12}{pct(c['precision']):>10}{pct(c['recall']):>8}   {c['tp']}/{c['fp']}/{c['fn']}")
            for line in errors(rows, gold):
                print("   ", line)

    print(f"\ntotal: ${total_cost:.4f} for {len(pdfs)} case(s), ${total_cost / len(pdfs):.4f} per case")
    return 1 if failed_any else 0


if __name__ == "__main__":
    sys.exit(main())
