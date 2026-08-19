"""Command line entry point.

    invoice-sync run            # the daily job: scan, extract, post what is safe
    invoice-sync run --dry-run  # same decisions, nothing written to NetSuite
    invoice-sync status         # ledger counts and the review queue
    invoice-sync extract FILE   # what the parser reads off one PDF
    invoice-sync text FILE      # the layout-preserved text behind that
    invoice-sync vendors NAME   # find a vendor's internal ID to put in the config
    invoice-sync check          # validate config, credentials, and connectivity
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .config import Config
from .extract import extract_invoice
from .ledger import Ledger
from .models import Status
from .netsuite import NetSuiteClient, NetSuiteError
from .pdf_text import extract_text
from .pipeline import render_report, run

DEFAULT_CONFIG = "config.yaml"


def _load(args) -> Config:
    path = Path(args.config).expanduser()
    if not path.exists():
        sys.exit(f"Config not found: {path}\nCopy config.example.yaml to {path} and edit it.")
    return Config.load(path)


def cmd_run(args) -> int:
    config = _load(args)
    report = run(config, dry_run=args.dry_run, limit=args.limit)
    print(render_report(report) if not args.json else json.dumps(report, indent=2))
    failed = report["totals"].get(Status.FAILED.value, 0)
    return 1 if failed else 0


def cmd_status(args) -> int:
    config = _load(args)
    with Ledger(config.ledger_path) as ledger:
        counts = ledger.counts()
        print(f"Ledger: {config.ledger_path}")
        print("  " + (", ".join(f"{status}: {count}" for status, count in counts.items()) or "empty"))
        pending = ledger.by_status(Status.NEEDS_REVIEW, Status.FAILED)
        if not pending:
            print("\nNothing waiting for review.")
            return 0
        print(f"\n{len(pending)} invoice(s) waiting:\n")
        for row in pending:
            print(f"  [{row['status']}] {row['vendor_name']} #{row['invoice_number']} ${row['amount']}")
            print(f"      file: {row['source_path']}")
            for reason in json.loads(row["payload"] or "{}").get("issues", []):
                print(f"      - {reason}")
            if row["error"]:
                print(f"      error: {row['error']}")
    return 0


def cmd_extract(args) -> int:
    invoice = extract_invoice(args.file)
    print(json.dumps(invoice.as_dict(), indent=2))
    return 0


def cmd_text(args) -> int:
    print(extract_text(args.file))
    return 0


def cmd_vendors(args) -> int:
    try:
        client = NetSuiteClient()
        rows = client.find_vendor(args.name)
    except NetSuiteError as error:
        sys.exit(str(error))
    if not rows:
        print(f"No NetSuite vendor matched '{args.name}'.")
        return 1
    print(f"{'internal id':<14}{'entity id':<24}company name")
    for row in rows:
        print(f"{str(row.get('id','')):<14}{str(row.get('entityid','')):<24}{row.get('companyname','')}")
    return 0


def cmd_check(args) -> int:
    config = _load(args)
    ok = True
    print(f"Config:        {args.config}")
    print(f"Watch folder:  {config.watch_folder}", "" if config.watch_folder.is_dir() else "  [MISSING]")
    ok &= config.watch_folder.is_dir()
    print(f"Ledger:        {config.ledger_path}")
    print(f"Vendors mapped: {len(config.vendors)}")
    if not config.vendors:
        print("  No vendor rules configured — every invoice will be held for review.")
    if missing := config.missing_credentials():
        print(f"Credentials:   MISSING {', '.join(missing)}")
        ok = False
    else:
        print(f"Credentials:   present for account {os.environ.get('NETSUITE_ACCOUNT_ID')}")
        try:
            rows = NetSuiteClient().suiteql("SELECT id, companyname FROM vendor", limit=1)
            print(f"NetSuite:      reachable (sample query returned {len(rows)} row)")
        except NetSuiteError as error:
            print(f"NetSuite:      FAILED — {error}\n               {json.dumps(error.detail)[:500]}")
            ok = False
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="invoice-sync", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=os.environ.get("INVOICE_SYNC_CONFIG", DEFAULT_CONFIG))
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="scan the folder and post new invoices")
    run_parser.add_argument("--dry-run", action="store_true", help="decide everything, write nothing")
    run_parser.add_argument("--limit", type=int, help="process at most N files")
    run_parser.add_argument("--json", action="store_true", help="print the raw run report")
    run_parser.set_defaults(func=cmd_run)

    sub.add_parser("status", help="show the ledger and review queue").set_defaults(func=cmd_status)

    extract_parser = sub.add_parser("extract", help="show what the parser reads off a PDF")
    extract_parser.add_argument("file")
    extract_parser.set_defaults(func=cmd_extract)

    text_parser = sub.add_parser("text", help="dump the layout-preserved text of a PDF")
    text_parser.add_argument("file")
    text_parser.set_defaults(func=cmd_text)

    vendors_parser = sub.add_parser("vendors", help="search NetSuite for a vendor's internal ID")
    vendors_parser.add_argument("name")
    vendors_parser.set_defaults(func=cmd_vendors)

    sub.add_parser("check", help="validate config, credentials, and connectivity").set_defaults(func=cmd_check)

    args = parser.parse_args(argv)
    return args.func(args)
