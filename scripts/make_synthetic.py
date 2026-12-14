"""Builds three synthetic medical-record PDFs and their gold labels. No real patient data.

case_a: clean typed medication list (1 page)
case_b: 3-page chart, medications inside narrative notes, with traps (allergy, declined drug,
        family history, a discontinued drug, a page with no medications)
case_c: case-b-style content rasterized, rotated and degraded into an image-only scan (2 pages)
"""
import io
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "data")
W, H = letter


def write_pdf(path: Path, pages: list) -> None:
    c = canvas.Canvas(str(path), pagesize=letter)
    for lines in pages:
        y = H - 72
        for size, text in lines:
            c.setFont("Helvetica-Bold" if size > 11 else "Helvetica", size)
            c.drawString(72, y, text)
            y -= size + 7
        c.showPage()
    c.save()


def scan(src: Path, dst: Path, seed: int) -> None:
    """Rasterize each page, skew it, blur it, add speckle, save as an image-only PDF."""
    rng = random.Random(seed)
    images = []
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-png", "-r", "110", str(src), f"{tmp}/p"], check=True)
        for png in sorted(Path(tmp).glob("p*.png")):
            img = Image.open(png).convert("L")
            img = img.rotate(rng.uniform(-2.2, 2.2), expand=False, fillcolor=255)
            img = img.filter(ImageFilter.GaussianBlur(0.8))
            px = img.load()
            for _ in range(int(img.width * img.height * 0.004)):
                px[rng.randrange(img.width), rng.randrange(img.height)] = rng.choice((0, 90, 255))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=38)
            images.append(Image.open(io.BytesIO(buf.getvalue())).convert("RGB"))
    images[0].save(dst, "PDF", save_all=True, append_images=images[1:], resolution=110)


def med(page, name, dose, frequency, start_date, prescriber, status="active"):
    return dict(page=page, name=name, dose=dose, frequency=frequency,
                start_date=start_date, prescriber=prescriber, status=status)


CASE_A = [[
    (14, "Lakeview Family Medicine - Medication List"),
    (10, "Patient: Jordan Avery (synthetic)    DOB: 1961-04-09    MRN: SYN-000417"),
    (10, "Printed: 2026-03-02"),
    (10, ""),
    (11, "Active medications"),
    (10, "Lisinopril 10 mg, once daily. Started 2024-01-15. Prescriber: Dr. Elena Park"),
    (10, "Metformin 500 mg, twice daily with meals. Started 2023-06-02. Prescriber: Dr. Elena Park"),
    (10, "Atorvastatin 20 mg, nightly. Started 2022-11-20. Prescriber: Dr. Samuel Ortiz"),
    (10, "Levothyroxine 75 mcg, every morning. Started 2019-08-05. Prescriber: Dr. Elena Park"),
    (10, ""),
    (11, "Allergies"),
    (10, "Penicillin (rash). Sulfa drugs (hives)."),
]]
GOLD_A = [
    med(1, "Lisinopril", "10 mg", "once daily", "2024-01-15", "Dr. Elena Park"),
    med(1, "Metformin", "500 mg", "twice daily with meals", "2023-06-02", "Dr. Elena Park"),
    med(1, "Atorvastatin", "20 mg", "nightly", "2022-11-20", "Dr. Samuel Ortiz"),
    med(1, "Levothyroxine", "75 mcg", "every morning", "2019-08-05", "Dr. Elena Park"),
]

CASE_B = [
    [
        (14, "Northgate Internal Medicine - Progress Note"),
        (10, "Patient: Morgan Ellis (synthetic)    DOB: 1954-10-22    Visit: 2026-02-11"),
        (10, ""),
        (11, "History of present illness"),
        (10, "Returns for follow-up of atrial fibrillation and hypertension. Reports good adherence."),
        (10, "Dr. Priya Raman started Apixaban 5 mg BID on 2025-09-03 after the cardiology consult."),
        (10, "Continues Metoprolol succinate 50 mg daily, started 2025-09-03 by Dr. Priya Raman."),
        (10, ""),
        (11, "Allergies"),
        (10, "Codeine (nausea). Patient reports intolerance to Amoxicillin."),
        (10, ""),
        (11, "Family history"),
        (10, "Mother took Warfarin for many years. Father had type 2 diabetes."),
    ],
    [
        (14, "Northgate Internal Medicine - Progress Note (continued)"),
        (10, "Patient: Morgan Ellis (synthetic)    Visit: 2026-02-11"),
        (10, ""),
        (11, "Assessment and plan"),
        (10, "Blood pressure above goal. Dr. Hannah Cole started Amlodipine 5 mg once daily on 2026-02-11."),
        (10, "Hydrochlorothiazide 25 mg daily was discontinued on 2026-02-11 due to low potassium."),
        (10, "Discussed adding Rosuvastatin. Patient declined; will revisit at next visit."),
        (10, "Takes Acetaminophen as needed for knee pain."),
    ],
    [
        (14, "Northgate Internal Medicine - Billing Summary"),
        (10, "Patient: Morgan Ellis (synthetic)    Visit: 2026-02-11"),
        (10, ""),
        (10, "Office visit, established patient, level 4. Copay collected: $30.00."),
        (10, "Next appointment: 2026-05-13 at 9:40 AM."),
    ],
]
GOLD_B = [
    med(1, "Apixaban", "5 mg", "BID", "2025-09-03", "Dr. Priya Raman"),
    med(1, "Metoprolol succinate", "50 mg", "daily", "2025-09-03", "Dr. Priya Raman"),
    med(2, "Amlodipine", "5 mg", "once daily", "2026-02-11", "Dr. Hannah Cole"),
    med(2, "Hydrochlorothiazide", "25 mg", "daily", None, None, status="discontinued"),
    med(2, "Acetaminophen", None, "as needed", None, None),
]

CASE_C = [
    [
        (14, "Riverside Clinic - Discharge Medication Reconciliation"),
        (10, "Patient: Casey Brandt (synthetic)    DOB: 1970-02-17    Discharged: 2026-01-28"),
        (10, ""),
        (11, "Continue at home"),
        (10, "Sertraline 50 mg, once daily. Started 2025-05-14. Prescriber: Dr. Naomi Feld"),
        (10, "Omeprazole 20 mg, every morning before breakfast. Started 2025-11-30. Prescriber: Dr. Luis Mora"),
        (10, "Gabapentin 300 mg, three times daily. Started 2026-01-26. Prescriber: Dr. Luis Mora"),
    ],
    [
        (14, "Riverside Clinic - Discharge Medication Reconciliation (page 2)"),
        (10, "Patient: Casey Brandt (synthetic)"),
        (10, ""),
        (11, "Stopped during this admission"),
        (10, "Ibuprofen 600 mg, every 8 hours. Discontinued 2026-01-27 (stomach pain)."),
        (10, ""),
        (11, "New at discharge"),
        (10, "Ondansetron 4 mg, every 8 hours as needed. Started 2026-01-28. Prescriber: Dr. Naomi Feld"),
        (10, ""),
        (11, "Allergies"),
        (10, "Latex. Morphine (itching)."),
    ],
]
GOLD_C = [
    med(1, "Sertraline", "50 mg", "once daily", "2025-05-14", "Dr. Naomi Feld"),
    med(1, "Omeprazole", "20 mg", "every morning before breakfast", "2025-11-30", "Dr. Luis Mora"),
    med(1, "Gabapentin", "300 mg", "three times daily", "2026-01-26", "Dr. Luis Mora"),
    med(2, "Ibuprofen", "600 mg", "every 8 hours", None, None, status="discontinued"),
    med(2, "Ondansetron", "4 mg", "every 8 hours as needed", "2026-01-28", "Dr. Naomi Feld"),
]

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    write_pdf(OUT / "case_a_typed_list.pdf", CASE_A)
    write_pdf(OUT / "case_b_narrative_chart.pdf", CASE_B)
    with tempfile.TemporaryDirectory() as tmp:
        clean = Path(tmp) / "c.pdf"
        write_pdf(clean, CASE_C)
        scan(clean, OUT / "case_c_scanned.pdf", seed=7)
    for name, gold in (("case_a_typed_list", GOLD_A), ("case_b_narrative_chart", GOLD_B), ("case_c_scanned", GOLD_C)):
        (OUT / f"{name}.gold.json").write_text(json.dumps(gold, indent=2) + "\n")
    print("wrote 3 PDFs and 3 gold files to", OUT)
