"""Configuration: what folder to watch, how to reach NetSuite, and when to post unattended.

Secrets never live in the config file. Credentials come from the environment so the
config can be committed and reviewed like any other code.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from .models import Confidence

ENV_VARS = (
    "NETSUITE_ACCOUNT_ID",
    "NETSUITE_CONSUMER_KEY",
    "NETSUITE_CONSUMER_SECRET",
    "NETSUITE_TOKEN_ID",
    "NETSUITE_TOKEN_SECRET",
)


def _normalize(name: str) -> str:
    """Casefold a company name for matching: drop punctuation and legal suffixes."""
    name = re.sub(r"[^\w\s&]", " ", name.lower())
    name = re.sub(r"\b(inc|llc|llp|plc|pc|pllc|ltd|co|corp|company|the)\b", " ", name)
    return " ".join(name.split())


@dataclass
class VendorRule:
    """Maps a vendor as they print their name onto their NetSuite record."""

    match: list[str]
    netsuite_vendor_id: str
    name: str = ""
    expense_account: str = ""
    department: str = ""
    klass: str = ""
    location: str = ""
    auto_post: bool = True

    def matches(self, vendor_name: str) -> bool:
        candidate = _normalize(vendor_name)
        return any(
            (alias := _normalize(pattern)) and (alias in candidate or candidate in alias)
            for pattern in self.match
        )


@dataclass
class Config:
    watch_folder: Path = Path("invoices/inbox")
    recursive: bool = True
    patterns: list[str] = field(default_factory=lambda: ["*.pdf", "*.PDF"])
    # How long a file must sit unchanged before it is considered fully delivered.
    settle_seconds: int = 15
    # Where to move a file once its bill posts. Unset leaves files where they are.
    archive_folder: Path | None = None
    ledger_path: Path = Path("state/ledger.sqlite3")
    output_folder: Path = Path("state/runs")

    netsuite_account_id: str = ""
    subsidiary_id: str = ""
    currency_id: str = ""
    default_expense_account: str = ""
    department_id: str = ""
    class_id: str = ""
    location_id: str = ""
    # 1 = Pending Approval, 2 = Approved. Defaults to pending: an automation should
    # put bills in front of an approver, not through the approval step.
    approval_status: str = "1"
    custom_form_id: str = ""

    # Posting policy
    min_confidence: Confidence = Confidence.HIGH
    max_auto_amount: Decimal | None = Decimal("10000.00")
    require_known_vendor: bool = True
    post_line_items: bool = True

    vendors: list[VendorRule] = field(default_factory=list)
    expense_accounts: dict[str, str] = field(default_factory=dict)
    notify_email: str = ""

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        path = Path(path).expanduser()
        with open(path) as handle:
            raw: dict[str, Any] = yaml.safe_load(handle) or {}
        return cls.from_dict(raw, base=path.parent)

    @classmethod
    def from_dict(cls, raw: dict[str, Any], base: Path = Path(".")) -> "Config":
        watch = raw.get("watch", {}) or {}
        netsuite = raw.get("netsuite", {}) or {}
        posting = raw.get("posting", {}) or {}
        state = raw.get("state", {}) or {}

        def resolve(value: str | None, default: str) -> Path:
            candidate = Path(str(value or default)).expanduser()
            return candidate if candidate.is_absolute() else (base / candidate).resolve()

        max_auto = posting.get("max_auto_amount", "10000.00")
        vendors = [
            VendorRule(
                match=[entry["match"]] if isinstance(entry.get("match"), str) else list(entry.get("match", [])),
                netsuite_vendor_id=str(entry.get("netsuite_vendor_id", "")),
                name=str(entry.get("name", "")),
                expense_account=str(entry.get("expense_account", "")),
                department=str(entry.get("department", "")),
                klass=str(entry.get("class", "")),
                location=str(entry.get("location", "")),
                auto_post=bool(entry.get("auto_post", True)),
            )
            for entry in raw.get("vendors", []) or []
        ]

        return cls(
            watch_folder=resolve(watch.get("folder"), "invoices/inbox"),
            recursive=bool(watch.get("recursive", True)),
            patterns=list(watch.get("patterns") or ["*.pdf", "*.PDF"]),
            settle_seconds=int(watch.get("settle_seconds", 15)),
            archive_folder=resolve(watch["archive_folder"], "") if watch.get("archive_folder") else None,
            ledger_path=resolve(state.get("ledger"), "state/ledger.sqlite3"),
            output_folder=resolve(state.get("runs"), "state/runs"),
            netsuite_account_id=str(netsuite.get("account_id", os.environ.get("NETSUITE_ACCOUNT_ID", ""))),
            subsidiary_id=str(netsuite.get("subsidiary_id", "")),
            currency_id=str(netsuite.get("currency_id", "")),
            default_expense_account=str(netsuite.get("default_expense_account", "")),
            department_id=str(netsuite.get("department_id", "")),
            class_id=str(netsuite.get("class_id", "")),
            location_id=str(netsuite.get("location_id", "")),
            approval_status=str(netsuite.get("approval_status", "1")),
            custom_form_id=str(netsuite.get("custom_form_id", "")),
            min_confidence=Confidence(str(posting.get("min_confidence", "high")).lower()),
            max_auto_amount=None if max_auto in (None, "", "none") else Decimal(str(max_auto)),
            require_known_vendor=bool(posting.get("require_known_vendor", True)),
            post_line_items=bool(posting.get("post_line_items", True)),
            vendors=vendors,
            expense_accounts={str(k): str(v) for k, v in (raw.get("expense_accounts") or {}).items()},
            notify_email=str((raw.get("notifications") or {}).get("email", "")),
        )

    def vendor_for(self, vendor_name: str | None) -> VendorRule | None:
        if not vendor_name:
            return None
        return next((rule for rule in self.vendors if rule.matches(vendor_name)), None)

    def account_for(self, expense_code: str | None, vendor: VendorRule | None) -> str:
        """Resolve the GL account to charge, most specific source first."""
        if expense_code and expense_code in self.expense_accounts:
            return self.expense_accounts[expense_code]
        if vendor and vendor.expense_account:
            return vendor.expense_account
        return self.default_expense_account

    def missing_credentials(self) -> list[str]:
        return [name for name in ENV_VARS if not os.environ.get(name)]
