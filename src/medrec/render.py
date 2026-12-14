"""PDF -> per-page PNG and per-page text layer, using poppler (pdftoppm, pdftotext)."""
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass
class Page:
    number: int          # 1-indexed
    png: bytes
    text: str            # empty string for image-only (scanned) pages


def page_count(pdf: Path) -> int:
    out = subprocess.run(["pdfinfo", str(pdf)], check=True, capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("Pages:"):
            return int(line.split()[1])
    raise ValueError(f"pdfinfo gave no page count for {pdf}")


def load_pages(pdf: Path, dpi: int = 150) -> List[Page]:
    pages = []
    with tempfile.TemporaryDirectory() as tmp:
        for n in range(1, page_count(pdf) + 1):
            stem = Path(tmp) / f"p{n}"
            subprocess.run(
                ["pdftoppm", "-png", "-r", str(dpi), "-f", str(n), "-l", str(n), "-singlefile", str(pdf), str(stem)],
                check=True, capture_output=True,
            )
            text = subprocess.run(
                ["pdftotext", "-layout", "-f", str(n), "-l", str(n), str(pdf), "-"],
                check=True, capture_output=True, text=True,
            ).stdout
            pages.append(Page(number=n, png=stem.with_suffix(".png").read_bytes(), text=text.strip()))
    return pages
