"""Posting policy, duplicate protection, and payload shape."""

import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import STATEMENT as FIXTURE

from invoice_sync.config import Config
from invoice_sync.extract import extract_invoice
from invoice_sync.ledger import Ledger
from invoice_sync.models import Confidence, Status
from invoice_sync.netsuite import Credentials, NetSuiteClient, build_vendor_bill
from invoice_sync.pipeline import decide, process_file, run

BASE_CONFIG = {
    "netsuite": {
        "account_id": "1234567_SB1",
        "subsidiary_id": "2",
        "currency_id": "1",
        "approval_status": "1",
    },
    "posting": {"min_confidence": "high", "max_auto_amount": "10000.00", "require_known_vendor": True},
    "vendors": [{"name": "Harlow Brandt & Quinn", "match": ["Harlow Brandt"],
                 "netsuite_vendor_id": "482", "expense_account": "191"}],
    "expense_accounts": {"630": "191"},
}


def config(**overrides) -> Config:
    raw = json.loads(json.dumps(BASE_CONFIG))
    for section, values in overrides.items():
        raw.setdefault(section, {}).update(values) if isinstance(values, dict) else raw.update({section: values})
    return Config.from_dict(raw)


def invoice():
    return extract_invoice(str(FIXTURE))


def test_mapped_vendor_with_a_clean_read_may_post():
    conf, inv = config(), invoice()
    rule = conf.vendor_for(inv.vendor_name.value)
    inv.vendor_name.confidence = Confidence.HIGH  # mapping identifies the vendor
    assert decide(inv, conf, rule) == []


def test_unmapped_vendor_is_held():
    conf, inv = config(), invoice()
    reasons = decide(inv, conf, None)
    assert any("not mapped to a NetSuite vendor" in reason for reason in reasons)


def test_amount_over_the_ceiling_is_held():
    conf, inv = config(posting={"max_auto_amount": "1000.00"}), invoice()
    rule = conf.vendor_for(inv.vendor_name.value)
    inv.vendor_name.confidence = Confidence.HIGH
    assert any("over the unattended ceiling" in reason for reason in decide(inv, conf, rule))


def test_low_confidence_field_is_held():
    conf, inv = config(), invoice()
    rule = conf.vendor_for(inv.vendor_name.value)
    inv.vendor_name.confidence = Confidence.HIGH
    inv.current_amount.confidence = Confidence.MEDIUM
    assert any("confidence" in reason for reason in decide(inv, conf, rule))


def test_vendor_marked_manual_is_held():
    conf = config()
    conf.vendors[0].auto_post = False
    inv = invoice()
    assert any("manual review" in reason for reason in decide(inv, conf, conf.vendors[0]))


# ---- payload ---------------------------------------------------------------


def payload():
    conf, inv = config(), invoice()
    return build_vendor_bill(inv, conf, conf.vendor_for(inv.vendor_name.value))


def test_payload_bills_current_charges_only():
    """The statement's balance due is 4315.00; the bill is this period's 1455.00."""
    items = payload()["expense"]["items"]
    assert sum(item["amount"] for item in items) == 1455.00


def test_payload_uses_the_vendors_invoice_number_as_reference():
    assert payload()["tranId"] == "48123"


def test_payload_defaults_to_pending_approval():
    """An automation creates the bill; a person still approves it."""
    assert payload()["approvalStatus"] == {"id": "1"}


def test_payload_charges_the_account_mapped_from_the_expense_code():
    assert payload()["expense"]["items"][0]["account"] == {"id": "191"}


def test_reconciling_detail_becomes_one_expense_line_each():
    items = payload()["expense"]["items"]
    assert len(items) == 2
    assert [item["amount"] for item in items] == [923.00, 532.00]
    assert "grant closeout" in items[0]["memo"]
    assert items[0]["memo"].startswith("07/03/2026")


def test_payload_carries_subsidiary_and_date():
    built = payload()
    assert built["subsidiary"] == {"id": "2"}
    assert built["tranDate"] == "2026-08-14"


def test_line_items_collapse_to_one_line_when_they_do_not_reconcile():
    conf, inv = config(), invoice()
    inv.line_items[0].amount = Decimal("999.00")  # detail no longer sums to the total
    items = build_vendor_bill(inv, conf, conf.vendor_for(inv.vendor_name.value))["expense"]["items"]
    assert len(items) == 1
    assert items[0]["amount"] == 1455.00  # the amount owed, never the broken detail


# ---- duplicate protection --------------------------------------------------


class FakeClient(NetSuiteClient):
    """A NetSuite that records what it was asked to do."""

    def __init__(self, existing=None):
        self.dry_run = False
        self.credentials = Credentials("1234567_SB1", "k", "s", "t", "ts")
        self.existing = existing
        self.created: list[dict] = []

    def find_existing_bill(self, vendor_id, invoice_number):
        return self.existing

    def create_vendor_bill(self, payload):
        self.created.append(payload)
        return "9001"


def prepared(tmp_path: Path):
    conf = config()
    conf.ledger_path = tmp_path / "ledger.sqlite3"
    conf.watch_folder = tmp_path / "inbox"
    conf.watch_folder.mkdir()
    conf.settle_seconds = 0  # the fixtures are written milliseconds before the run
    target = conf.watch_folder / FIXTURE.name
    target.write_bytes(FIXTURE.read_bytes())
    return conf, target


def test_a_clean_invoice_posts_once_and_only_once(tmp_path):
    conf, target = prepared(tmp_path)
    client = FakeClient()
    with Ledger(conf.ledger_path) as ledger:
        first = process_file(target, conf, ledger, client, dry_run=False)
        assert first.invoice.status is Status.POSTED
        assert first.netsuite_id == "9001"
        # The same file, seen again the next morning.
        second = process_file(target, conf, ledger, client, dry_run=False)
    assert second is None
    assert len(client.created) == 1


def test_the_same_invoice_under_a_new_filename_is_not_posted_twice(tmp_path):
    conf, target = prepared(tmp_path)
    client = FakeClient()
    with Ledger(conf.ledger_path) as ledger:
        process_file(target, conf, ledger, client, dry_run=False)
        renamed = target.with_name("scan-copy-of-48123.pdf")
        renamed.write_bytes(target.read_bytes() + b"\n%% re-saved by the scanner\n")
        again = process_file(renamed, conf, ledger, client, dry_run=False)
    assert again.invoice.status is Status.DUPLICATE
    assert len(client.created) == 1


def test_an_invoice_already_keyed_into_netsuite_by_hand_is_not_duplicated(tmp_path):
    conf, target = prepared(tmp_path)
    client = FakeClient(existing={"id": "7777", "tranid": "48123"})
    with Ledger(conf.ledger_path) as ledger:
        outcome = process_file(target, conf, ledger, client, dry_run=False)
    assert outcome.invoice.status is Status.DUPLICATE
    assert outcome.netsuite_id == "7777"
    assert client.created == []


def test_a_posted_file_moves_to_the_archive(tmp_path):
    conf, target = prepared(tmp_path)
    conf.archive_folder = tmp_path / "posted"
    with Ledger(conf.ledger_path) as ledger:
        process_file(target, conf, ledger, FakeClient(), dry_run=False)
    assert not target.exists()
    assert (conf.archive_folder / FIXTURE.name).exists()


def test_dry_run_writes_nothing_but_still_decides(tmp_path):
    conf, target = prepared(tmp_path)
    client = FakeClient()
    with Ledger(conf.ledger_path) as ledger:
        outcome = process_file(target, conf, ledger, client, dry_run=True)
    assert outcome.invoice.status is Status.READY
    assert client.created == []


def test_run_reports_and_persists(tmp_path):
    conf, _ = prepared(tmp_path)
    conf.output_folder = tmp_path / "runs"
    report = run(conf, dry_run=True)
    assert report["files_scanned"] == 1
    assert report["totals"]["ready"] == 1
    assert list((tmp_path / "runs").glob("run-*.md"))


def test_unreadable_file_fails_alone_without_stopping_the_run(tmp_path):
    conf, _ = prepared(tmp_path)
    conf.output_folder = tmp_path / "runs"
    (conf.watch_folder / "not-really.pdf").write_bytes(b"this is not a pdf")
    report = run(conf, dry_run=True)
    assert report["totals"]["ready"] == 1
    assert report["totals"]["needs_review"] == 1  # the junk file is queued, not fatal
