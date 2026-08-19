"""Turn layout-preserved invoice text into a structured `Invoice`.

The extractor is label-driven: it looks for the words a human reads to find each
value ("Invoice #", "Balance due"), then takes what sits beside them. Where a label
is absent it falls back to structural heuristics and says so, by lowering the field's
confidence, so the pipeline can hold the invoice instead of guessing into the ledger.

The single most important rule lives in `_extract_amounts`: what gets billed is the
*current* charges, never the statement balance. A legal or utility invoice routinely
shows "Previous balance" and "Balance due" alongside this period's work; posting the
balance re-pays everything already paid.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from .models import Confidence, Field, Invoice, LineItem, file_hash
from .pdf_text import extract_text

MONEY = re.compile(r"\$?\s*(\(?-?\d{1,3}(?:,\d{3})*\.\d{2}\)?|\(?-?\d+\.\d{2}\)?)")
DATE_TOKEN = re.compile(
    r"\b(\d{1,2}/\d{1,2}/\d{2,4}|\d{4}-\d{2}-\d{2}|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4})\b",
    re.IGNORECASE,
)
DATE_FORMATS = ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y")

INVOICE_NUMBER = re.compile(
    r"(?:invoice|inv|bill|statement)\s*(?:number|no\.?|nbr|#)?\s*[#:.]?\s*([A-Z0-9][A-Z0-9\-/]{2,})",
    re.IGNORECASE,
)
# Labels that mark this period's charges, as opposed to an account balance.
CURRENT_LABELS = re.compile(
    r"total\s+current|current\s+(?:charges|amount|invoice)|invoice\s+total|"
    r"total\s+(?:this|for\s+this)\s+(?:invoice|period|statement)|"
    r"for\s+(?:professional\s+)?services\s+rendered|total\s+services|"
    r"^\s*(?:sub)?total\b",
    re.IGNORECASE,
)
PREVIOUS_LABELS = re.compile(r"previous\s+(?:balance|due)|prior\s+balance|balance\s+forward", re.IGNORECASE)
BALANCE_LABELS = re.compile(r"balance\s+due|total\s+due|amount\s+due|please\s+pay|pay\s+this\s+amount", re.IGNORECASE)
PAYMENT_LABELS = re.compile(r"payment|credit|adjustment|received|thank\s+you", re.IGNORECASE)
TERMS = re.compile(r"net\s+(\d{1,3})\b", re.IGNORECASE)
DUE_LABEL = re.compile(r"due\s+(?:date|on|by)\b", re.IGNORECASE)
# A trailing "- 630" on a reference line is a GL/expense code in most AP templates.
EXPENSE_CODE = re.compile(r"[-–]\s*(\d{3,6})\s*$")
# An explicit separator is required: a bare "re" with no colon matches inside ordinary
# words ("Presidio Street") and would turn a street address into the bill's memo.
REFERENCE_LABEL = re.compile(
    r"\b(?:in\s+reference\s+to|regarding|matter|project|our\s+file|re)\b\s*[:#]\s*(.+)",
    re.IGNORECASE,
)


def money(text: str) -> Decimal | None:
    """Parse the first currency amount in `text`. Parenthesised values are negative."""
    match = MONEY.search(text)
    if not match:
        return None
    raw = match.group(1)
    negative = raw.startswith("(") and raw.endswith(")")
    try:
        value = Decimal(raw.strip("()").replace(",", ""))
    except InvalidOperation:
        return None
    return -value if negative else value


def all_money(text: str) -> list[Decimal]:
    """Every currency amount in `text`, left to right."""
    return [amount for token in MONEY.findall(text) if (amount := money(token)) is not None]


def parse_date(text: str) -> date | None:
    """Parse the first date in `text` across the formats invoices commonly use."""
    match = DATE_TOKEN.search(text)
    if not match:
        return None
    token = re.sub(r"\s+", " ", match.group(1)).strip()
    for fmt in DATE_FORMATS:
        try:
            parsed = datetime.strptime(token, fmt).date()
        except ValueError:
            continue
        # A two-digit year parsed as 19xx is almost certainly this century.
        if parsed.year < 1990:
            parsed = parsed.replace(year=parsed.year + 100)
        return parsed
    return None


def _rows(text: str) -> list[str]:
    return [row for row in (line.rstrip() for line in text.replace("\f", "\n").split("\n")) if row.strip()]


def _labelled_amount(rows: list[str], label: re.Pattern[str], exclude: re.Pattern[str] | None = None):
    """Find the amount on the row carrying `label`, or on the row just below it.

    Returns (amount, source_row) or (None, "").
    """
    for index, row in enumerate(rows):
        if not label.search(row):
            continue
        if exclude and exclude.search(row):
            continue
        amounts = all_money(row)
        if amounts:
            # The rightmost figure on a totals row is the extended amount; anything
            # to its left is a quantity, rate, or hours column.
            return amounts[-1], row
        if index + 1 < len(rows) and (below := all_money(rows[index + 1])):
            return below[-1], f"{row} / {rows[index + 1]}"
    return None, ""


def _extract_vendor(rows: list[str], invoice: Invoice) -> None:
    """The vendor is the letterhead: the first substantive row of page one."""
    for row in rows[:6]:
        cleaned = row.strip()
        if len(cleaned) < 3 or MONEY.search(cleaned) or DATE_TOKEN.search(cleaned):
            continue
        if re.fullmatch(r"[\W\d]+", cleaned):
            continue
        invoice.vendor_name = Field(cleaned, Confidence.MEDIUM, row)
        return
    invoice.flag("Could not identify the vendor from the letterhead.")


def _looks_like_a_number(token: str) -> bool:
    """An invoice reference contains at least one digit and is not a date or amount."""
    token = token.strip(" .:")
    return bool(token) and any(ch.isdigit() for ch in token) and not DATE_TOKEN.fullmatch(token)


def _extract_invoice_number(rows: list[str], invoice: Invoice, filename: str) -> None:
    for index, row in enumerate(rows):
        match = INVOICE_NUMBER.search(row)
        # An invoice number contains a digit. Without that test the label pattern
        # happily captures the next word on rows like "Invoice Date: ...".
        if match and _looks_like_a_number(match.group(1)):
            invoice.invoice_number = Field(match.group(1).strip(" .:"), Confidence.MEDIUM, row)
            break
        # "Invoice #" as a bare column header, with the value on the next row.
        if re.search(r"invoice\s*#|invoice\s+no", row, re.IGNORECASE) and index + 1 < len(rows):
            candidates = re.findall(r"\b([A-Za-z0-9][A-Za-z0-9\-/]{2,})\b", rows[index + 1])
            if found := next((c for c in candidates if _looks_like_a_number(c)), None):
                invoice.invoice_number = Field(found, Confidence.LOW, rows[index + 1])
                break
    else:
        invoice.flag("No invoice number found.")
        return

    # Vendors routinely put the invoice number in the filename. When both agree,
    # that is independent corroboration and the field is trustworthy.
    number = invoice.invoice_number.value or ""
    if number and re.search(rf"(?<!\d){re.escape(number)}(?!\d)", filename):
        invoice.invoice_number.confidence = Confidence.HIGH
        invoice.invoice_number.source += f"  [confirmed by filename: {filename}]"


def _extract_dates(rows: list[str], invoice: Invoice) -> None:
    for row in rows:
        if DUE_LABEL.search(row) and (due := parse_date(row)):
            invoice.due_date = Field(due, Confidence.HIGH, row)
            break

    for row in rows:
        if re.search(r"invoice\s+date|date\s+of\s+invoice|billing\s+date", row, re.IGNORECASE):
            if parsed := parse_date(row):
                invoice.invoice_date = Field(parsed, Confidence.HIGH, row)
                return

    # No labelled invoice date: take the standalone date in the header block. A date
    # written out in full ("August 14, 2026") is the letterhead date, not a line item.
    for row in rows[:14]:
        parsed = parse_date(row)
        if parsed and not MONEY.search(row):
            spelled_out = bool(re.search(r"[A-Za-z]{3}", DATE_TOKEN.search(row).group(1)))
            invoice.invoice_date = Field(
                parsed, Confidence.HIGH if spelled_out else Confidence.MEDIUM, row
            )
            return
    invoice.flag("No invoice date found.")


def _extract_amounts(rows: list[str], invoice: Invoice) -> None:
    """Resolve what this invoice is actually asking to be paid for this period."""
    previous, previous_row = _labelled_amount(rows, PREVIOUS_LABELS)
    if previous is not None:
        invoice.previous_balance = Field(previous, Confidence.HIGH, previous_row)

    balance, balance_row = _labelled_amount(rows, BALANCE_LABELS)
    if balance is not None:
        invoice.balance_due = Field(balance, Confidence.HIGH, balance_row)

    current, current_row = _labelled_amount(rows, CURRENT_LABELS, exclude=PAYMENT_LABELS)
    if current is not None:
        invoice.current_amount = Field(current, Confidence.HIGH, current_row)
    elif balance is not None and previous is not None:
        # No explicit current-charges line: back it out of the statement arithmetic.
        invoice.current_amount = Field(
            balance - previous, Confidence.MEDIUM, f"derived: {balance_row} minus {previous_row}"
        )
        invoice.note(
            f"No current-charges line found; billed amount derived as balance due "
            f"({balance}) minus previous balance ({previous})."
        )
    elif balance is not None:
        # A balance with no prior-balance line is usually a plain invoice where the
        # two are the same, but it can also be a statement whose prior balance we
        # failed to read — the difference is a double payment, so it gets reviewed.
        invoice.current_amount = Field(balance, Confidence.LOW, balance_row)
        invoice.note("Only a balance-due figure was found; confirm it excludes prior unpaid invoices.")
    else:
        invoice.flag("No billable amount found.")
        return

    if previous is not None and previous != 0:
        invoice.note(
            f"Statement carries a previous balance of {previous}; posting only this "
            f"period's charges of {invoice.current_amount.value}."
        )
        if balance is not None and (expected := previous + invoice.current_amount.value) != balance:
            invoice.flag(
                f"Statement does not reconcile: previous ({previous}) + current "
                f"({invoice.current_amount.value}) = {expected}, but balance due is {balance}."
            )

    amount = invoice.current_amount.value
    if amount is not None and amount <= 0:
        invoice.flag(f"Billed amount is {amount}; credits and zero-value invoices need a human.")


def _extract_line_items(rows: list[str], invoice: Invoice) -> None:
    """Collect detail rows: a service date on the left, an extended amount on the right."""
    for row in rows:
        leading = DATE_TOKEN.match(row.strip())
        if not leading:
            continue
        amounts = all_money(row)
        if not amounts:
            continue
        columns = [part.strip() for part in re.split(r"\s{2,}", row.strip()) if part.strip()]
        pieces = []
        for part in columns:
            # A date column can absorb the timekeeper's initials when the two are only
            # a single space apart, so strip dates out of each column rather than
            # discarding any column that starts with one.
            part = DATE_TOKEN.sub("", part).strip()
            if not part or MONEY.fullmatch(part) or re.fullmatch(r"[\d.,$]+", part):
                continue  # amount, quantity, or rate column
            pieces.append(part)
        description = " ".join(pieces).strip(" .-")
        initials = ""
        if head := re.match(r"^([A-Z]{2,4})\b", description):
            initials, description = head.group(1), description[head.end():].strip()
        quantity = amounts[-2] if len(amounts) > 1 else None
        invoice.line_items.append(
            LineItem(
                description=description or "(no description)",
                amount=amounts[-1],
                service_date=parse_date(leading.group(0)),
                quantity=quantity,
                initials=initials,
            )
        )

    if not invoice.line_items:
        invoice.note("No itemised detail rows were found; the bill will post as a single line.")
        return

    total = sum(item.amount for item in invoice.line_items)
    current = invoice.current_amount.value
    if current is not None and total != current:
        invoice.note(
            f"Line items total {total}, which differs from the billed amount {current}; "
            f"posting the billed amount as a single line."
        )


def _extract_reference(rows: list[str], invoice: Invoice) -> None:
    for row in rows:
        match = REFERENCE_LABEL.search(row)
        if not match:
            continue
        reference = match.group(1).strip()
        if not reference or MONEY.search(reference):
            continue
        invoice.memo = Field(reference, Confidence.HIGH, row)
        if code := EXPENSE_CODE.search(reference):
            invoice.expense_code = Field(code.group(1), Confidence.MEDIUM, row)
        return


def extract_invoice(path: str, text: str | None = None) -> Invoice:
    """Read `path` and return the structured invoice, with confidence on every field."""
    raw = text if text is not None else extract_text(path)
    invoice = Invoice(source_path=path, raw_text=raw)
    try:
        invoice.source_hash = file_hash(path)
    except OSError:
        invoice.source_hash = ""

    rows = _rows(raw)
    if not rows:
        invoice.flag("No text layer in the PDF; it is probably a scan and needs OCR.")
        return invoice

    filename = path.rsplit("/", 1)[-1]
    _extract_vendor(rows, invoice)
    _extract_invoice_number(rows, invoice, filename)
    _extract_dates(rows, invoice)
    _extract_amounts(rows, invoice)
    _extract_line_items(rows, invoice)
    _extract_reference(rows, invoice)

    if not invoice.due_date and invoice.invoice_date:
        for row in rows:
            if terms := TERMS.search(row):
                invoice.due_date = Field(
                    invoice.invoice_date.value + timedelta(days=int(terms.group(1))),
                    Confidence.MEDIUM,
                    row,
                )
                break
    return invoice
