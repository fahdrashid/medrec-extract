"""Per-field precision and recall against hand-written gold. No blended score."""
from collections import defaultdict
from typing import Dict, List

from .ground import squash

FIELDS = ("dose", "frequency", "start_date", "prescriber", "status")


def _key(row: dict) -> tuple:
    return (row["page"], squash(row["name"]))


def score(predicted: List[dict], gold: List[dict]) -> Dict[str, dict]:
    pred, want = {_key(r): r for r in predicted}, {_key(r): r for r in gold}
    found = pred.keys() & want.keys()

    out = {"medication": {
        "tp": len(found), "fp": len(pred.keys() - want.keys()), "fn": len(want.keys() - pred.keys()),
    }}
    counts = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    for row in gold:                       # a missed medication misses all of its fields too
        if _key(row) not in found:
            for f in FIELDS:
                if row.get(f):
                    counts[f]["fn"] += 1
    for key in found:
        for f in FIELDS:
            p, g = pred[key].get(f), want[key].get(f)
            if p and g and squash(p) == squash(g):
                counts[f]["tp"] += 1
            else:
                if p:
                    counts[f]["fp"] += 1   # wrong value, or a value the page does not state
                if g:
                    counts[f]["fn"] += 1
    out.update({f: counts[f] for f in FIELDS})

    for c in out.values():
        c["precision"] = c["tp"] / (c["tp"] + c["fp"]) if c["tp"] + c["fp"] else None
        c["recall"] = c["tp"] / (c["tp"] + c["fn"]) if c["tp"] + c["fn"] else None
    return out


def errors(predicted: List[dict], gold: List[dict]) -> List[str]:
    pred, want = {_key(r): r for r in predicted}, {_key(r): r for r in gold}
    lines = [f"MISSED  p{k[0]} {want[k]['name']}" for k in sorted(want.keys() - pred.keys())]
    lines += [f"EXTRA   p{k[0]} {pred[k]['name']}" for k in sorted(pred.keys() - want.keys())]
    for k in sorted(pred.keys() & want.keys()):
        for f in FIELDS:
            p, g = pred[k].get(f), want[k].get(f)
            if squash(p or "") != squash(g or ""):
                lines.append(f"WRONG   p{k[0]} {want[k]['name']} {f}: got {p!r}, gold {g!r}")
    return lines
