"""Generate the test invoices.

The fixtures are synthetic — no real vendor, client, or amount appears in this
repository — but they are built to reproduce the properties that make real invoices
hard to read:

* text drawn in an order unrelated to reading order, so values and their labels are
  far apart in the content stream;
* the whole page drawn through a scaling matrix, as billing systems that lay out in
  thousandths of an inch do;
* a statement that carries a previous balance alongside this period's charges;
* one file with an uncompressed content stream and one Flate-compressed, since both
  turn up in the wild.

Regenerate with:  python3 tests/fixtures/make_fixtures.py
"""

from __future__ import annotations

import zlib
from pathlib import Path

PAGE_WIDTH, PAGE_HEIGHT = 612, 792
SCALE = 0.12  # the page is drawn through this, exactly as the source invoices are


def escape(text: str) -> str:
    return text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")


def content_stream(items: list[tuple[float, float, float, str]]) -> bytes:
    """Build a content stream drawing `items` as (x, y_from_top, size, text), in the
    order given — which is deliberately not reading order."""
    out = [f"q 1 0 0 1 0 {PAGE_HEIGHT - 1} cm {SCALE} 0 0 {SCALE} 0 0 cm", "BT 1 0 0 1 0 0 Tm"]
    cursor_x = cursor_y = 0.0
    current_size = None
    for x, y, size, text in items:
        scaled_size = round(size / SCALE)
        if scaled_size != current_size:
            out.append(f"/F1 {scaled_size} Tf")
            current_size = scaled_size
        target_x, target_y = x / SCALE, -y / SCALE
        # Relative moves, so position depends on replaying the whole stream in order.
        out.append(f"{target_x - cursor_x:.0f} {target_y - cursor_y:.0f} Td({escape(text)})Tj")
        cursor_x, cursor_y = target_x, target_y
    out.append("ET Q")
    return "\n".join(out).encode("latin-1")


def build_pdf(path: Path, items: list[tuple[float, float, float, str]], compress: bool) -> None:
    stream = content_stream(items)
    filter_entry = ""
    if compress:
        stream = zlib.compress(stream)
        filter_entry = "/Filter/FlateDecode"

    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 {PAGE_WIDTH} {PAGE_HEIGHT}]"
        f"/Resources<</Font<</F1 5 0 R>>>>/Contents 4 0 R>>".encode(),
        f"<</Length {len(stream)}{filter_entry}>>\nstream\n".encode() + stream + b"\nendstream",
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"

    xref_at = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        pdf += f"{offset:010d} 00000 n \n".encode()
    pdf += (
        f"trailer\n<</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{xref_at}\n%%EOF\n".encode()
    )
    path.write_bytes(bytes(pdf))


# An outside-counsel statement: this period's work billed on top of an unpaid balance.
# Drawn totals-first, right column before left, to prove the reader rebuilds the rows.
STATEMENT = [
    (300, 470, 10, "$4,315.00"),           # value drawn long before its label
    (72, 470, 10, "Balance due"),
    (300, 452, 10, "$2,860.00"),
    (72, 452, 10, "Previous balance"),
    (72, 60, 14, "Harlow Brandt & Quinn"),
    (72, 78, 9, "410 West Presidio Street"),
    (72, 90, 9, "Suite 720"),
    (72, 102, 9, "Tucson, AZ 85701"),
    (72, 114, 9, "Tel: 520-555-0134"),
    (72, 170, 10, "Northgate Water District"),
    (72, 182, 10, "P.O. Box 4120"),
    (72, 194, 10, "Marana, AZ 85653"),
    (400, 170, 10, "August 14, 2026"),
    (400, 200, 10, "Invoice #"),
    (470, 200, 10, "48123"),
    (72, 230, 10, "In Reference To:"),
    (170, 230, 10, "Outside Expense - Legal Services - 630"),
    (72, 270, 10, "Professional Services"),
    (330, 290, 9, "Hours"),
    (420, 290, 9, "Amount"),
    (72, 320, 10, "7/3/2026"),
    (120, 320, 10, "RJ"),
    (150, 320, 10, "Draft grant closeout."),
    (335, 320, 10, "2.60"),
    (415, 320, 10, "923.00"),
    (72, 338, 10, "7/17/2026"),
    (120, 338, 10, "RJ"),
    (150, 338, 10, "Review district covenants."),
    (335, 338, 10, "1.50"),
    (415, 338, 10, "532.00"),
    (72, 380, 10, "For professional services rendered"),
    (335, 380, 10, "4.10"),
    (410, 380, 10, "$1,455.00"),
    (72, 560, 9, "Firm EIN 00-0000000"),
]

# A straightforward invoice with no balance section, in a compressed stream.
PLAIN = [
    (72, 60, 14, "Sonora Field Services LLC"),
    (72, 78, 9, "1200 East Yavapai Road"),
    (72, 90, 9, "Phoenix, AZ 85004"),
    (400, 120, 10, "Invoice Date: 08/03/2026"),
    (400, 138, 10, "Invoice No: SF-20416"),
    (400, 156, 10, "Terms: Net 30"),
    (72, 200, 10, "Meter pit inspection - August"),
    (430, 200, 10, "2,140.00"),
    (72, 218, 10, "Mileage"),
    (430, 218, 10, "185.50"),
    (72, 260, 10, "Total"),
    (425, 260, 10, "$2,325.50"),
]

if __name__ == "__main__":
    here = Path(__file__).parent
    build_pdf(here / "Harlow_Brandt_Outside_Exp._48123.pdf", STATEMENT, compress=False)
    build_pdf(here / "sonora-field-services-SF-20416.pdf", PLAIN, compress=True)
    print("wrote", *(p.name for p in sorted(here.glob("*.pdf"))))
