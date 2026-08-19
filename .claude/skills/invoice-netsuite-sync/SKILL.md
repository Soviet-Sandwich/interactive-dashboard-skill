---
name: invoice-netsuite-sync
description: >
  Operate the daily invoice → NetSuite vendor bill automation in invoice-netsuite-sync/.
  Use when the user asks to run the invoice sync, check what it posted, work through the
  review queue, add or map a vendor, teach it a new invoice layout, chase a bill that did
  not post, or change the schedule. Also trigger on "did the invoices go in", "what's
  waiting for review", "post this invoice to NetSuite", or when they drop an invoice PDF
  and want it entered.
---

# Operating the invoice → NetSuite sync

The automation lives in `invoice-netsuite-sync/`. It scans a watch folder, extracts each
invoice, and creates a NetSuite vendor bill for the ones it can read confidently. Anything
it cannot is queued rather than guessed at. Your job in a session is the judgement the
unattended run deliberately refuses to make.

Run every command from `invoice-netsuite-sync/`.

## The rules that do not bend

1. **Bill the current charges, never the balance due.** A statement showing "Previous
   balance $2,860.00 / Balance due $4,315.00" is asking for $1,455.00 of new work. Posting
   the balance re-pays invoices already paid. The extractor knows this; do not override it
   when you hand-enter something.
2. **New bills stay Pending Approval.** Reading a PDF is not approving a payment. Never
   flip `approval_status` to `2` on the user's behalf.
3. **Never delete or hand-edit `state/ledger.sqlite3`.** It is the only record of what has
   already been posted; losing it means duplicate bills on the next run.
4. **Never post a vendor that is not mapped.** An invoice from an unrecognised vendor is a
   question for the user, not a new vendor record you create.

## Common requests

### "Run it" / "did anything come in?"

```bash
./scripts/run-daily.sh                # the real thing
DRY_RUN=1 ./scripts/run-daily.sh      # decide everything, write nothing
PYTHONPATH=src python3 -m invoice_sync status
```

Report what posted, what is held and why, and the total posted amount. The full report for
each run is in `state/runs/run-*.md`.

### "What's waiting for review?"

`invoice-sync status` lists them with the reason each was held. For each one, read the
invoice yourself (`invoice-sync extract FILE` shows every field with the source line it
came from, `invoice-sync text FILE` shows the raw layout) and tell the user what the
parser saw versus what the document says. Then propose the specific fix:

| Reason it was held | The fix |
|---|---|
| Vendor not mapped | Find the NetSuite ID (`invoice-sync vendors "name"`), add a `vendors:` entry |
| Field read with low confidence | Check the source line; if the layout is new, see below |
| Amount over the ceiling | The user decides — raise `max_auto_amount` or key it in themselves |
| Statement does not reconcile | Real discrepancy: show them the arithmetic, do not post |
| No text layer (scanned) | Needs OCR upstream; the automation will not read it |

### "It read this invoice wrong" / a new vendor layout

1. `PYTHONPATH=src python3 -m invoice_sync text FILE` — see what the layout engine produced.
2. `PYTHONPATH=src python3 -m invoice_sync extract FILE` — see which row each field keyed on.
3. Fix it in `src/invoice_sync/extract.py`, usually by adding a label pattern to the module
   constants (`CURRENT_LABELS`, `INVOICE_NUMBER`, ...). Prefer widening a label over adding
   a vendor-specific branch.
4. **Add the invoice as a test fixture** in `tests/` — a redacted text sample is enough, as
   `extract_invoice(path, text=...)` takes text directly. Then `python3 -m pytest tests/ -q`.

Never loosen a confidence rule to make an invoice pass. Lowering the bar to clear one
document is how a wrong number reaches the general ledger.

### "Add this vendor"

```bash
PYTHONPATH=src python3 -m invoice_sync vendors "harlow"   # needs credentials
```

Add to `config.yaml` under `vendors:` with the internal ID, and map the GL account. Confirm
the account with the user rather than inferring it — expense coding is their call.

### "Change the schedule"

`./scripts/install-schedule.sh 07:30` re-installs at a new local time;
`./scripts/install-schedule.sh --uninstall` removes it.

## When the user drops an invoice PDF into the chat

Extract it (`invoice-sync extract`), show the parsed fields and what the vendor bill would
look like, and say whether the automation would have posted it unattended or held it. If
they want it posted, put the file in the watch folder and run the sync — that keeps the
ledger's duplicate protection intact, which a one-off direct API call would bypass.
