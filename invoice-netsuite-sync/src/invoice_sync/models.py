"""Data model for an extracted invoice.

Every field carries the confidence and the source text it came from. A bill posted
into the general ledger is hard to unwind, so the pipeline needs to know not just
what it read but how sure it is, and a human reviewing a held invoice needs to see
the line the parser actually keyed on.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any, Generic, TypeVar

T = TypeVar("T")


class Confidence(str, Enum):
    """How much the extractor trusts one field."""

    HIGH = "high"  # matched an explicit label, or reconciled against another field
    MEDIUM = "medium"  # matched a positional or structural heuristic
    LOW = "low"  # guessed from weak signal
    MISSING = "missing"

    @property
    def rank(self) -> int:
        return {"high": 3, "medium": 2, "low": 1, "missing": 0}[self.value]


@dataclass
class Field(Generic[T]):
    """One extracted value plus the evidence for it."""

    value: T | None = None
    confidence: Confidence = Confidence.MISSING
    source: str = ""

    def __bool__(self) -> bool:
        return self.value is not None

    def as_dict(self) -> dict[str, Any]:
        value = self.value
        if isinstance(value, (Decimal, date)):
            value = str(value)
        return {"value": value, "confidence": self.confidence.value, "source": self.source}


@dataclass
class LineItem:
    """One billed line. `amount` is the extended amount for the line."""

    description: str
    amount: Decimal
    service_date: date | None = None
    quantity: Decimal | None = None
    initials: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "amount": str(self.amount),
            "service_date": self.service_date.isoformat() if self.service_date else None,
            "quantity": str(self.quantity) if self.quantity is not None else None,
            "initials": self.initials,
        }


class Status(str, Enum):
    """Where an invoice stands in the pipeline."""

    PENDING = "pending"  # extracted, not yet decided
    READY = "ready"  # clean enough to post unattended
    NEEDS_REVIEW = "needs_review"  # a human must look before it posts
    POSTED = "posted"  # a vendor bill exists in NetSuite
    DUPLICATE = "duplicate"  # already in the ledger or already in NetSuite
    FAILED = "failed"  # posting was attempted and errored


@dataclass
class Invoice:
    """An invoice read off a PDF, before it becomes a NetSuite vendor bill."""

    source_path: str
    source_hash: str = ""
    vendor_name: Field[str] = field(default_factory=Field)
    invoice_number: Field[str] = field(default_factory=Field)
    invoice_date: Field[date] = field(default_factory=Field)
    due_date: Field[date] = field(default_factory=Field)
    # The amount actually being billed this cycle. Never the statement balance.
    current_amount: Field[Decimal] = field(default_factory=Field)
    previous_balance: Field[Decimal] = field(default_factory=Field)
    balance_due: Field[Decimal] = field(default_factory=Field)
    memo: Field[str] = field(default_factory=Field)
    bill_to: Field[str] = field(default_factory=Field)
    expense_code: Field[str] = field(default_factory=Field)
    line_items: list[LineItem] = field(default_factory=list)
    raw_text: str = ""
    # Issues block unattended posting; notes are context for whoever reviews.
    issues: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    status: Status = Status.PENDING

    # Fields that must be present and trustworthy before a bill posts unattended.
    REQUIRED = ("vendor_name", "invoice_number", "invoice_date", "current_amount")

    def flag(self, issue: str) -> None:
        """Record a problem serious enough to hold the invoice for review."""
        if issue not in self.issues:
            self.issues.append(issue)

    def note(self, note: str) -> None:
        """Record context for a human without holding the invoice."""
        if note not in self.notes:
            self.notes.append(note)

    @property
    def dedupe_key(self) -> str:
        """Identity of the *invoice*, independent of the file that carried it.

        The same PDF can arrive twice under different names, and a vendor can resend
        a corrected copy. Vendor plus invoice number is the pair a human would use to
        say "we already have this one".
        """
        vendor = (self.vendor_name.value or "unknown").strip().lower()
        vendor = " ".join(vendor.split())
        number = (self.invoice_number.value or "").strip().lower()
        if not number:
            # No invoice number to key on: fall back to the file's own bytes so a
            # re-scan of the same file still dedupes.
            return f"{vendor}|hash:{self.source_hash[:16]}"
        return f"{vendor}|{number}"

    @property
    def confidence(self) -> Confidence:
        """Overall confidence: the weakest required field."""
        return min(
            (getattr(self, name).confidence for name in self.REQUIRED),
            key=lambda c: c.rank,
            default=Confidence.MISSING,
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "source_path": self.source_path,
            "source_hash": self.source_hash,
            "dedupe_key": self.dedupe_key,
            "status": self.status.value,
            "confidence": self.confidence.value,
            "issues": self.issues,
            "notes": self.notes,
            "line_items": [item.as_dict() for item in self.line_items],
            **{
                name: getattr(self, name).as_dict()
                for name in (
                    "vendor_name",
                    "invoice_number",
                    "invoice_date",
                    "due_date",
                    "current_amount",
                    "previous_balance",
                    "balance_due",
                    "memo",
                    "bill_to",
                    "expense_code",
                )
            },
        }


def file_hash(path: str) -> str:
    """SHA-256 of a file's bytes, used to detect re-delivery of an identical file."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()
