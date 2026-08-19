"""Extraction tests.

The fixtures are synthetic but built to the shape of real vendor invoices: an
outside-counsel statement that carries an unpaid balance, and a plain invoice in a
compressed content stream. See `fixtures/make_fixtures.py`.
"""

from datetime import date
from decimal import Decimal

from conftest import PLAIN, STATEMENT
from invoice_sync.extract import extract_invoice, money, parse_date
from invoice_sync.models import Confidence
from invoice_sync.pdf_text import extract_text


def test_layout_extraction_recovers_reading_order():
    """The fixture draws the totals first and right columns before their labels."""
    text = extract_text(str(STATEMENT))
    assert text.splitlines()[0] == "Harlow Brandt & Quinn"
    assert "Invoice #  48123" in text
    assert "Balance due  $4,315.00" in text
    # Drawn first in the content stream, last on the page.
    assert text.index("Previous balance") > text.index("Professional Services")


def test_compressed_content_streams_are_read():
    text = extract_text(str(PLAIN))
    assert "Invoice No: SF-20416" in text
    assert "Total  $2,325.50" in text


def test_reads_every_header_field():
    invoice = extract_invoice(str(STATEMENT))
    assert invoice.vendor_name.value == "Harlow Brandt & Quinn"
    assert invoice.invoice_number.value == "48123"
    assert invoice.invoice_date.value == date(2026, 8, 14)
    assert invoice.memo.value == "Outside Expense - Legal Services - 630"
    assert invoice.expense_code.value == "630"


def test_bills_current_charges_not_the_statement_balance():
    """The whole point: pay this period's work, not the running balance."""
    invoice = extract_invoice(str(STATEMENT))
    assert invoice.current_amount.value == Decimal("1455.00")
    assert invoice.previous_balance.value == Decimal("2860.00")
    assert invoice.balance_due.value == Decimal("4315.00")
    assert invoice.current_amount.value != invoice.balance_due.value
    assert any("previous balance" in note.lower() for note in invoice.notes)


def test_statement_that_reconciles_raises_no_issue():
    invoice = extract_invoice(str(STATEMENT))
    assert invoice.issues == []
    assert invoice.confidence is Confidence.MEDIUM  # the vendor is unmapped until configured


def test_invoice_number_corroborated_by_filename():
    invoice = extract_invoice(str(STATEMENT))
    assert invoice.invoice_number.confidence is Confidence.HIGH
    assert "confirmed by filename" in invoice.invoice_number.source


def test_line_items_parsed_and_reconciled():
    invoice = extract_invoice(str(STATEMENT))
    assert len(invoice.line_items) == 2
    first, second = invoice.line_items
    assert (first.service_date, first.amount, first.quantity) == (date(2026, 7, 3), Decimal("923.00"), Decimal("2.60"))
    assert "grant closeout" in first.description
    assert second.amount == Decimal("532.00")
    # Initials survive even when the date column absorbs them.
    assert first.initials == second.initials == "RJ"
    assert sum(item.amount for item in invoice.line_items) == invoice.current_amount.value


def test_street_address_is_not_mistaken_for_a_reference_line():
    """Regression: a bare "re" pattern matched inside "Presidio Street"."""
    invoice = extract_invoice(str(STATEMENT))
    assert "Street" not in (invoice.memo.value or "")


def test_plain_invoice_without_a_balance_section():
    invoice = extract_invoice(str(PLAIN))
    assert invoice.vendor_name.value == "Sonora Field Services LLC"
    assert invoice.invoice_number.value == "SF-20416"
    assert invoice.invoice_date.value == date(2026, 8, 3)
    assert invoice.due_date.value == date(2026, 9, 2)  # Net 30 from the invoice date
    assert invoice.current_amount.value == Decimal("2325.50")
    assert invoice.issues == []


def test_invoice_date_label_is_not_read_as_the_invoice_number():
    """Regression: the label pattern captured the word "Date" from "Invoice Date:"."""
    invoice = extract_invoice(str(PLAIN))
    assert invoice.invoice_number.value == "SF-20416"


STATEMENT_WITHOUT_CURRENT_LINE = """\
Acme Consulting LLP
Invoice #  A-9910
Invoice Date: 03/05/2026
Previous balance  $500.00
Balance due  $1,250.00
"""


def test_current_amount_derived_when_no_current_line_exists():
    invoice = extract_invoice("acme-A-9910.pdf", text=STATEMENT_WITHOUT_CURRENT_LINE)
    assert invoice.current_amount.value == Decimal("750.00")
    # Derived, not read: not trusted enough to post unattended under the default policy.
    assert invoice.current_amount.confidence is Confidence.MEDIUM
    assert any("derived" in note.lower() for note in invoice.notes)


BROKEN_STATEMENT = """\
Acme Consulting LLP
Invoice #  A-9911
Invoice Date: 03/05/2026
Total current charges  $400.00
Previous balance  $500.00
Balance due  $1,250.00
"""


def test_statement_that_does_not_reconcile_is_flagged():
    invoice = extract_invoice("acme-A-9911.pdf", text=BROKEN_STATEMENT)
    assert invoice.current_amount.value == Decimal("400.00")
    assert any("does not reconcile" in issue for issue in invoice.issues)


def test_credits_are_held_for_a_human():
    invoice = extract_invoice("cm.pdf", text="Acme Consulting LLP\nInvoice #  CM-22\nTotal  $-150.00\n")
    assert any("credits" in issue.lower() for issue in invoice.issues)


def test_a_payment_line_is_not_read_as_the_amount_billed():
    text = "Acme Consulting LLP\nInvoice #  A-1\nInvoice Date: 03/05/2026\nPayment received - thank you  $900.00\nTotal  $120.00\n"
    assert extract_invoice("a.pdf", text=text).current_amount.value == Decimal("120.00")


def test_scanned_pdf_with_no_text_layer_is_flagged():
    invoice = extract_invoice("scan.pdf", text="")
    assert any("OCR" in issue for issue in invoice.issues)


def test_money_and_date_helpers():
    assert money("$1,136.00") == Decimal("1136.00")
    assert money("(45.00)") == Decimal("-45.00")
    assert money("no digits here") is None
    assert parse_date("August 14, 2026") == date(2026, 8, 14)
    assert parse_date("7/3/26") == date(2026, 7, 3)
    assert parse_date("2026-07-03") == date(2026, 7, 3)


def test_dedupe_key_is_vendor_plus_number():
    assert extract_invoice(str(STATEMENT)).dedupe_key == "harlow brandt & quinn|48123"


def test_dedupe_key_falls_back_to_file_contents_without_a_number():
    invoice = extract_invoice("mystery.pdf", text="Acme Consulting LLP\nTotal  $10.00\n")
    assert invoice.dedupe_key.startswith("acme consulting llp|hash:")
