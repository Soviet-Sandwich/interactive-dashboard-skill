# Daily invoice → NetSuite vendor bills

Every morning at 8am this checks a folder for invoices that have arrived, reads each one,
and creates the matching vendor bill in NetSuite. Invoices it cannot read with confidence
are queued for a person instead of guessed at, and nothing it creates is approved for
payment — that decision stays with you.

It is a plain Python package with two runtime dependencies, a SQLite ledger, and a
scheduler entry. There is no server to keep running.

## What one morning looks like

```
$ ./scripts/run-daily.sh

# Invoice sync 20260819T150004Z

Watched `/Users/you/Invoices/Inbox` — 3 file(s) examined, 3 needing action.

## Posted to NetSuite (1)

- **Harlow Brandt & Quinn** — invoice 48123, $1455.00, dated 2026-08-14
  - file: `Harlow_Brandt_Outside_Exp._48123.pdf`
  - NetSuite bill: `18432`
  - note: Statement carries a previous balance of 2860.00; posting only this period's charges of 1455.00.

## Held for review (1)

- **Copperline Engineering** — invoice 7741, $14,200.00, dated 2026-08-18
  - file: `Copperline_7741.pdf`
  - Amount 14200.00 is over the unattended ceiling of 10000.00.

## Already in NetSuite (1)

- **Harlow Brandt & Quinn** — invoice 47990, $980.00, dated 2026-07-14
  - NetSuite already has vendor bill 18390 with reference 47990; nothing was created.
```

That third bucket is the one that matters most: the automation checks NetSuite itself
before creating anything, so an invoice somebody keyed in by hand yesterday does not
become a second bill today.

## The judgement call it makes

An invoice posts unattended only when **all** of these hold. Anything else is queued.

| Check | Why |
|---|---|
| The vendor is mapped to a NetSuite vendor ID | An unrecognised vendor is a question, not a new record |
| Vendor, invoice number, date, and amount all read at high confidence | High confidence means an explicit label was found and corroborated — for the invoice number, by the filename |
| Nothing about the document raised an issue | Statement arithmetic that does not reconcile, a credit, a scan with no text layer |
| The amount is under `max_auto_amount` | A ceiling you set, independent of how clean the read was |
| A GL account resolves | From the invoice's own expense code, else the vendor's, else the default |

### The trap this is built around

Outside-counsel and utility invoices are usually *statements*: they show this period's
charges, the prior unpaid balance, and the sum of both. The sample invoice reads

```
For professional services rendered   4.10   $1,455.00
Previous balance                            $2,860.00
Balance due                                 $4,315.00
```

The vendor bill is **$1,455.00**. Billing the $4,315.00 pays the previous balance a second
time. The extractor takes the current-charges line, checks that previous + current equals
the balance due, and holds the invoice if that arithmetic does not work out. When there is
no current-charges line at all it backs the figure out of the statement, marks it as
derived, and — under the default policy — sends it to review rather than posting it.

## Setup

### 1. Install

```bash
cd invoice-netsuite-sync
python3 -m pip install -r requirements.txt
python3 -m pytest tests/ -q          # 48 tests, no credentials needed
```

### 2. NetSuite credentials

Token-Based Authentication, which is what SuiteTalk REST expects:

1. **Setup → Company → Enable Features → SuiteCloud**: turn on *REST Web Services* and
   *Token-Based Authentication*.
2. **Setup → Integration → Manage Integrations → New**: create an integration record with
   Token-Based Authentication checked. Save the **consumer key and secret** — NetSuite
   shows them once.
3. **Setup → Users/Roles → Access Tokens → New**: pick the integration, a user, and a role
   that can create vendor bills and run SuiteQL. Save the **token ID and secret**.
4. Copy `.env.example` to `.env` and fill in all five values. `.env` is gitignored.

Use a sandbox account first (`NETSUITE_ACCOUNT_ID=1234567_SB1`). Then:

```bash
PYTHONPATH=src python3 -m invoice_sync check
```

This validates the config, confirms the credentials work, and reports what is missing.

### 3. Configure

```bash
cp config.example.yaml config.yaml
```

Set the watch folder, your subsidiary, and the posting policy. Then map each vendor —
this is the part that decides how much runs unattended:

```bash
PYTHONPATH=src python3 -m invoice_sync vendors "harlow"
# internal id   entity id               company name
# 482           V-1049                  Harlow Brandt & Quinn
```

```yaml
vendors:
  - name: Harlow Brandt & Quinn
    match: ["Harlow Brandt"]        # how they print their name on the letterhead
    netsuite_vendor_id: "482"
    expense_account: "191"          # internal ID of the GL account, e.g. 6300 Legal
```

The invoice's own code wins where it is mapped: `Outside Expense - Legal Services - 630`
is read as code `630`, so `expense_accounts: {"630": "191"}` routes it regardless of vendor.

### 4. Watch it run before letting it write

```bash
DRY_RUN=1 ./scripts/run-daily.sh
```

Every decision, nothing sent. Do this against a folder of real invoices until the report
says what you expect.

### 5. Schedule it

```bash
./scripts/install-schedule.sh          # daily at 08:00 local time
./scripts/install-schedule.sh 07:30    # or a time you pick
./scripts/install-schedule.sh --uninstall
```

launchd on macOS, a systemd user timer on Linux, cron as a fallback — whichever the
machine has. Both launchd and systemd catch up after the machine was asleep or off.

The machine running this needs to see the folder and reach NetSuite. A Google Drive,
Dropbox, OneDrive, or SharePoint folder synced to that machine is just a folder, so it
works unchanged; a cloud folder with no local sync would need the fetch step replaced.

## Commands

```bash
PYTHONPATH=src python3 -m invoice_sync run [--dry-run] [--limit N] [--json]
PYTHONPATH=src python3 -m invoice_sync status          # ledger counts and the review queue
PYTHONPATH=src python3 -m invoice_sync extract FILE    # every field, with the line it came from
PYTHONPATH=src python3 -m invoice_sync text FILE       # the layout-preserved text behind that
PYTHONPATH=src python3 -m invoice_sync vendors NAME    # find a vendor's internal ID
PYTHONPATH=src python3 -m invoice_sync check           # config, credentials, connectivity
```

`extract` is the one to reach for when something reads wrong — every field carries the
source row it was taken from:

```json
"current_amount": {
  "value": "1455.00",
  "confidence": "high",
  "source": "For professional services rendered  4.10  $1,455.00"
}
```

## How duplicates are prevented

Three independent layers, because a duplicate vendor bill is a duplicate payment:

1. **File contents** — a SHA-256 of every file already handled, so a re-scan is free.
2. **Invoice identity** — vendor plus invoice number, so the same invoice re-saved under a
   new name, or re-sent by the vendor, is recognised as the one already posted.
3. **NetSuite itself** — a SuiteQL lookup for an existing bill with that reference number
   under that vendor, which catches bills entered by hand outside this automation.

The ledger at `state/ledger.sqlite3` holds the first two. It is ordinary SQLite — read it
with any client — but do not delete it.

## Reading a new vendor's layout

`src/invoice_sync/pdf_text.py` replays the PDF's text-positioning operators and rebuilds
the page from where each string actually landed, so values stay on the same row as their
labels. `src/invoice_sync/extract.py` then works label-first: it looks for the words a
person reads to find each value, and lowers a field's confidence when it has to fall back
to position instead.

To teach it a new layout, widen a label pattern near the top of `extract.py` rather than
adding a vendor-specific branch, and add the invoice to `tests/` — `extract_invoice` takes
text directly, so a redacted sample is enough:

```python
def test_new_vendor_statement():
    invoice = extract_invoice("acme.pdf", text=ACME_SAMPLE)
    assert invoice.current_amount.value == Decimal("750.00")
```

Scanned invoices with no text layer are detected and held — they need OCR before this can
read them.

## Troubleshooting

| Symptom | Cause |
|---|---|
| `HTTP 401 INVALID_LOGIN` | Wrong account ID, or the token belongs to a different account. Sandbox IDs look like `1234567_SB1` |
| `HTTP 403 INSUFFICIENT_PERMISSION` | The token's role cannot create vendor bills or run SuiteQL |
| `USER_ERROR: Please enter value(s) for: Subsidiary` | OneWorld account — set `subsidiary_id` |
| `INVALID_KEY_OR_REF` on `account` | The expense account internal ID is wrong, or not valid for that subsidiary |
| Everything is held with "not mapped" | No `vendors:` entries yet — that is the intended default |
| A file was skipped entirely | It arrived within `settle_seconds`; the next run picks it up |

## Layout

```
src/invoice_sync/
  pdf_text.py   PDF content streams → text positioned as it appears on the page
  extract.py    positioned text → invoice fields, each with confidence and source
  models.py     Invoice, LineItem, Confidence, Status
  config.py     config.yaml + credentials from the environment
  watcher.py    folder scan, partial-file handling, archiving
  netsuite.py   SuiteTalk REST, OAuth 1.0a signing, vendor bill payloads
  ledger.py     SQLite record of everything seen and posted
  pipeline.py   the run: decide, post or hold, report
  cli.py        command line
scripts/
  run-daily.sh          the job the scheduler runs
  install-schedule.sh   installs it at 8am via launchd, systemd, or cron
```
