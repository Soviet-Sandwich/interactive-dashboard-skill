"""Durable record of every invoice the automation has seen.

This is what makes "any *new* invoice" a meaningful phrase: a daily job that rescans
the same folder must know what it already posted, and must keep knowing it across
restarts, re-deliveries, and files that get renamed or moved. SQLite because the
state has to survive the process and stay readable with a plain query.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .models import Invoice, Status

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoices (
    dedupe_key      TEXT PRIMARY KEY,
    vendor_name     TEXT,
    invoice_number  TEXT,
    invoice_date    TEXT,
    amount          TEXT,
    status          TEXT NOT NULL,
    netsuite_id     TEXT,
    source_path     TEXT,
    source_hash     TEXT,
    payload         TEXT,
    error           TEXT,
    first_seen      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS seen_files (
    source_hash     TEXT PRIMARY KEY,
    source_path     TEXT,
    dedupe_key      TEXT,
    first_seen      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS invoices_status ON invoices(status);
CREATE TABLE IF NOT EXISTS runs (
    run_id          TEXT PRIMARY KEY,
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    summary         TEXT
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Ledger:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        with closing(self.conn.cursor()) as cur:
            cur.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Ledger":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def seen_file(self, source_hash: str) -> sqlite3.Row | None:
        """Has this exact file content been processed before?"""
        if not source_hash:
            return None
        return self.conn.execute(
            "SELECT * FROM seen_files WHERE source_hash = ?", (source_hash,)
        ).fetchone()

    def get(self, dedupe_key: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM invoices WHERE dedupe_key = ?", (dedupe_key,)
        ).fetchone()

    def record(self, invoice: Invoice, netsuite_id: str = "", error: str = "") -> None:
        """Insert or update the ledger entry for `invoice`, preserving first_seen."""
        existing = self.get(invoice.dedupe_key)
        first_seen = existing["first_seen"] if existing else _now()
        self.conn.execute(
            """
            INSERT INTO invoices (dedupe_key, vendor_name, invoice_number, invoice_date,
                                  amount, status, netsuite_id, source_path, source_hash,
                                  payload, error, first_seen, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(dedupe_key) DO UPDATE SET
                status=excluded.status,
                netsuite_id=CASE WHEN excluded.netsuite_id != '' THEN excluded.netsuite_id
                                 ELSE invoices.netsuite_id END,
                source_path=excluded.source_path,
                source_hash=excluded.source_hash,
                payload=excluded.payload,
                error=excluded.error,
                amount=excluded.amount,
                updated_at=excluded.updated_at
            """,
            (
                invoice.dedupe_key,
                invoice.vendor_name.value or "",
                invoice.invoice_number.value or "",
                str(invoice.invoice_date.value or ""),
                str(invoice.current_amount.value or ""),
                invoice.status.value,
                netsuite_id,
                invoice.source_path,
                invoice.source_hash,
                json.dumps(invoice.as_dict()),
                error,
                first_seen,
                _now(),
            ),
        )
        if invoice.source_hash:
            self.conn.execute(
                """INSERT INTO seen_files (source_hash, source_path, dedupe_key, first_seen)
                   VALUES (?,?,?,?) ON CONFLICT(source_hash) DO NOTHING""",
                (invoice.source_hash, invoice.source_path, invoice.dedupe_key, _now()),
            )
        self.conn.commit()

    def by_status(self, *statuses: Status) -> list[sqlite3.Row]:
        placeholders = ",".join("?" for _ in statuses)
        return self.conn.execute(
            f"SELECT * FROM invoices WHERE status IN ({placeholders}) ORDER BY updated_at DESC",
            tuple(status.value for status in statuses),
        ).fetchall()

    def start_run(self, run_id: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO runs (run_id, started_at) VALUES (?,?)", (run_id, _now())
        )
        self.conn.commit()

    def finish_run(self, run_id: str, summary: dict) -> None:
        self.conn.execute(
            "UPDATE runs SET finished_at = ?, summary = ? WHERE run_id = ?",
            (_now(), json.dumps(summary), run_id),
        )
        self.conn.commit()

    def counts(self) -> dict[str, int]:
        rows = self.conn.execute("SELECT status, COUNT(*) AS n FROM invoices GROUP BY status")
        return {row["status"]: row["n"] for row in rows}
