"""The daily run: scan the folder, extract what is new, post what is safe to post.

The decision each invoice faces is in `decide`, and it is written to be readable by
whoever has to answer for the numbers: an invoice posts unattended only when the
vendor is mapped, every required field was read with high confidence, nothing about
the document raised an issue, and the amount is under the ceiling. Anything else is
held for review rather than guessed at, because a wrong vendor bill is a payment.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from . import watcher
from .config import Config, VendorRule
from .extract import extract_invoice
from .ledger import Ledger
from .models import Confidence, Invoice, Status
from .netsuite import NetSuiteClient, NetSuiteError, build_vendor_bill


@dataclass
class Outcome:
    """What happened to one invoice in one run."""

    invoice: Invoice
    reasons: list[str] = field(default_factory=list)
    netsuite_id: str = ""
    payload: dict | None = None
    error: str = ""

    def as_dict(self) -> dict:
        return {
            "file": self.invoice.source_path,
            "vendor": self.invoice.vendor_name.value,
            "invoice_number": self.invoice.invoice_number.value,
            "invoice_date": str(self.invoice.invoice_date.value or ""),
            "amount": str(self.invoice.current_amount.value or ""),
            "status": self.invoice.status.value,
            "reasons": self.reasons,
            "netsuite_id": self.netsuite_id,
            "error": self.error,
            "invoice_detail": self.invoice.as_dict(),
            "payload": self.payload,
        }


def decide(invoice: Invoice, config: Config, vendor_rule: VendorRule | None) -> list[str]:
    """Return the reasons this invoice must not post unattended. Empty means it may."""
    reasons: list[str] = []

    if vendor_rule is None:
        message = f"Vendor '{invoice.vendor_name.value or 'unknown'}' is not mapped to a NetSuite vendor."
        if config.require_known_vendor:
            reasons.append(message)
        else:
            invoice.note(message)
    elif not vendor_rule.auto_post:
        reasons.append(f"Vendor '{vendor_rule.name or vendor_rule.match[0]}' is configured for manual review.")

    for name in Invoice.REQUIRED:
        got = getattr(invoice, name)
        if not got:
            reasons.append(f"Missing {name.replace('_', ' ')}.")
        elif got.confidence.rank < config.min_confidence.rank:
            reasons.append(
                f"{name.replace('_', ' ').capitalize()} read with {got.confidence.value} confidence "
                f"(policy requires {config.min_confidence.value}): {got.source.strip()[:120]}"
            )

    reasons.extend(invoice.issues)

    amount = invoice.current_amount.value
    if amount is not None and config.max_auto_amount is not None and amount > config.max_auto_amount:
        reasons.append(f"Amount {amount} is over the unattended ceiling of {config.max_auto_amount}.")

    if not config.account_for(invoice.expense_code.value, vendor_rule):
        reasons.append("No GL account resolved for this invoice; set a default or map the expense code.")

    return reasons


def process_file(
    path: Path,
    config: Config,
    ledger: Ledger,
    client: NetSuiteClient | None,
    dry_run: bool,
) -> Outcome | None:
    """Extract one file and post it, hold it, or recognise it as already handled.

    Returns None when the file has been fully handled by a previous run and there is
    nothing to report.
    """
    invoice = extract_invoice(str(path))

    seen = ledger.seen_file(invoice.source_hash)
    if seen:
        previous = ledger.get(seen["dedupe_key"])
        if previous and previous["status"] in (Status.POSTED.value, Status.DUPLICATE.value):
            return None  # same bytes, already dealt with

    existing = ledger.get(invoice.dedupe_key)
    if existing and existing["status"] == Status.POSTED.value:
        invoice.status = Status.DUPLICATE
        outcome = Outcome(
            invoice,
            reasons=[
                f"Already posted as NetSuite vendor bill {existing['netsuite_id']} "
                f"from {existing['source_path']}."
            ],
            netsuite_id=existing["netsuite_id"] or "",
        )
        ledger.record(invoice, netsuite_id=outcome.netsuite_id)
        return outcome

    vendor_rule = config.vendor_for(invoice.vendor_name.value)
    if vendor_rule and invoice.vendor_name.value:
        # A vendor that matches a configured rule is identified, not guessed.
        invoice.vendor_name.confidence = Confidence.HIGH
        invoice.vendor_name.source += f"  [mapped to NetSuite vendor {vendor_rule.netsuite_vendor_id}]"

    reasons = decide(invoice, config, vendor_rule)
    if reasons:
        invoice.status = Status.NEEDS_REVIEW
        outcome = Outcome(invoice, reasons=reasons)
        if vendor_rule:
            outcome.payload = build_vendor_bill(invoice, config, vendor_rule)
        ledger.record(invoice)
        return outcome

    assert vendor_rule is not None
    payload = build_vendor_bill(invoice, config, vendor_rule)
    outcome = Outcome(invoice, payload=payload)

    if dry_run or client is None:
        invoice.status = Status.READY
        outcome.reasons = ["Dry run: nothing was sent to NetSuite."]
        ledger.record(invoice)
        return outcome

    try:
        duplicate = client.find_existing_bill(vendor_rule.netsuite_vendor_id, invoice.invoice_number.value or "")
        if duplicate:
            invoice.status = Status.DUPLICATE
            outcome.netsuite_id = str(duplicate.get("id", ""))
            outcome.reasons = [
                f"NetSuite already has vendor bill {outcome.netsuite_id} with reference "
                f"{invoice.invoice_number.value}; nothing was created."
            ]
            ledger.record(invoice, netsuite_id=outcome.netsuite_id)
            return outcome

        outcome.netsuite_id = client.create_vendor_bill(payload)
        invoice.status = Status.POSTED
        ledger.record(invoice, netsuite_id=outcome.netsuite_id)
    except NetSuiteError as error:
        invoice.status = Status.FAILED
        outcome.error = f"{error} :: {json.dumps(error.detail)[:1000]}"
        ledger.record(invoice, error=outcome.error)
        return outcome

    if config.archive_folder:
        try:
            moved = watcher.archive(path, config.archive_folder)
            invoice.note(f"Filed to {moved}")
        except OSError as error:
            invoice.note(f"Could not archive the file: {error}")
    return outcome


def run(config: Config, dry_run: bool = False, limit: int | None = None) -> dict:
    """Execute one full pass over the watch folder. Returns the run report."""
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    files = watcher.scan(config.watch_folder, config.patterns, config.recursive, config.settle_seconds)
    if limit:
        files = files[:limit]

    client: NetSuiteClient | None = None
    setup_error = ""
    if not dry_run:
        try:
            client = NetSuiteClient(dry_run=False)
        except NetSuiteError as error:
            # Without credentials the run still has value: everything is extracted and
            # queued, and the report says exactly what is missing.
            setup_error = str(error)
            dry_run = True

    outcomes: list[Outcome] = []
    with Ledger(config.ledger_path) as ledger:
        ledger.start_run(run_id)
        for path in files:
            try:
                outcome = process_file(path, config, ledger, client, dry_run)
            except Exception as error:  # a bad file must not stop the rest of the run
                invoice = Invoice(source_path=str(path))
                invoice.status = Status.FAILED
                invoice.flag(f"Unhandled error while processing: {error!r}")
                outcome = Outcome(invoice, reasons=invoice.issues, error=repr(error))
                ledger.record(invoice, error=repr(error))
            if outcome:
                outcomes.append(outcome)

        report = {
            "run_id": run_id,
            "watch_folder": str(config.watch_folder),
            "dry_run": dry_run,
            "setup_error": setup_error,
            "files_scanned": len(files),
            "results": [outcome.as_dict() for outcome in outcomes],
            "totals": {
                status.value: sum(1 for o in outcomes if o.invoice.status is status) for status in Status
            },
            "posted_amount": str(
                sum(
                    (o.invoice.current_amount.value or Decimal("0"))
                    for o in outcomes
                    if o.invoice.status is Status.POSTED
                )
            ),
            "ledger_totals": ledger.counts(),
        }
        ledger.finish_run(run_id, report["totals"])

    config.output_folder.mkdir(parents=True, exist_ok=True)
    (config.output_folder / f"run-{run_id}.json").write_text(json.dumps(report, indent=2))
    (config.output_folder / f"run-{run_id}.md").write_text(render_report(report))
    return report


def render_report(report: dict) -> str:
    """Human-readable summary of a run, for a terminal, an email, or a chat message."""
    lines = [
        f"# Invoice sync {report['run_id']}",
        "",
        f"Watched `{report['watch_folder']}` — {report['files_scanned']} file(s) examined, "
        f"{len(report['results'])} needing action.",
    ]
    if report["dry_run"]:
        lines.append("")
        lines.append("**Dry run — nothing was written to NetSuite.**")
    if report.get("setup_error"):
        lines.append(f"> Ran without posting: {report['setup_error']}")

    buckets: dict[str, list[dict]] = {}
    for result in report["results"]:
        buckets.setdefault(result["status"], []).append(result)

    headings = {
        "posted": "Posted to NetSuite",
        "ready": "Ready to post",
        "needs_review": "Held for review",
        "duplicate": "Already in NetSuite",
        "failed": "Failed",
    }
    for status, heading in headings.items():
        entries = buckets.get(status)
        if not entries:
            continue
        lines += ["", f"## {heading} ({len(entries)})", ""]
        for entry in entries:
            label = f"**{entry['vendor'] or 'Unknown vendor'}** — invoice {entry['invoice_number'] or '?'}"
            amount = f"${entry['amount']}" if entry["amount"] else "amount unknown"
            lines.append(f"- {label}, {amount}, dated {entry['invoice_date'] or '?'}")
            lines.append(f"  - file: `{Path(entry['file']).name}`")
            if entry["netsuite_id"]:
                lines.append(f"  - NetSuite bill: `{entry['netsuite_id']}`")
            for reason in entry["reasons"]:
                lines.append(f"  - {reason}")
            for note in entry["invoice_detail"].get("notes", []):
                lines.append(f"  - note: {note}")
            if entry["error"]:
                lines.append(f"  - error: {entry['error']}")
    return "\n".join(lines) + "\n"
