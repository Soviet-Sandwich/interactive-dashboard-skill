"""SuiteTalk REST client: create vendor bills and check for ones already there.

Authentication is NetSuite's Token-Based Authentication, which is OAuth 1.0a with
HMAC-SHA256 — signed here with the standard library rather than an OAuth package, so
the automation has no dependency that touches credentials.

Two things this client deliberately does:

* It looks for an existing bill before creating one. The ledger catches a file the
  automation itself has seen; only NetSuite knows whether somebody keyed the same
  invoice in by hand yesterday.
* It defaults new bills to Pending Approval. Reading a PDF correctly is not the same
  as deciding to pay it, and that decision stays with a person.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from urllib.parse import quote, urlsplit

import requests

RECORD_PATH = "/services/rest/record/v1"
SUITEQL_PATH = "/services/rest/query/v1/suiteql"
TIMEOUT = 60


class NetSuiteError(RuntimeError):
    """A SuiteTalk call failed. Carries the status and NetSuite's own error detail."""

    def __init__(self, message: str, status: int = 0, detail: Any = None):
        super().__init__(message)
        self.status = status
        self.detail = detail


def _pct(value: str) -> str:
    """Percent-encode per RFC 3986, which is what OAuth 1.0a signing requires."""
    return quote(str(value), safe="~-._")


@dataclass
class Credentials:
    account_id: str
    consumer_key: str
    consumer_secret: str
    token_id: str
    token_secret: str

    @classmethod
    def from_env(cls) -> "Credentials":
        missing = [
            name
            for name in (
                "NETSUITE_ACCOUNT_ID",
                "NETSUITE_CONSUMER_KEY",
                "NETSUITE_CONSUMER_SECRET",
                "NETSUITE_TOKEN_ID",
                "NETSUITE_TOKEN_SECRET",
            )
            if not os.environ.get(name)
        ]
        if missing:
            raise NetSuiteError(f"Missing NetSuite credentials in the environment: {', '.join(missing)}")
        return cls(
            account_id=os.environ["NETSUITE_ACCOUNT_ID"],
            consumer_key=os.environ["NETSUITE_CONSUMER_KEY"],
            consumer_secret=os.environ["NETSUITE_CONSUMER_SECRET"],
            token_id=os.environ["NETSUITE_TOKEN_ID"],
            token_secret=os.environ["NETSUITE_TOKEN_SECRET"],
        )

    @property
    def realm(self) -> str:
        """The realm NetSuite expects: the account ID, uppercase, underscores kept."""
        return self.account_id.upper()

    @property
    def host(self) -> str:
        """Account-specific REST host. Sandbox IDs (123456_SB1) become 123456-sb1."""
        return f"https://{self.account_id.lower().replace('_', '-')}.suitetalk.api.netsuite.com"


class NetSuiteClient:
    def __init__(self, credentials: Credentials | None = None, dry_run: bool = False):
        self.dry_run = dry_run
        self.credentials = credentials
        if not dry_run and credentials is None:
            self.credentials = Credentials.from_env()
        self.session = requests.Session()

    # ---- signing -------------------------------------------------------------

    def _auth_header(self, method: str, url: str) -> str:
        creds = self.credentials
        assert creds is not None
        oauth = {
            "oauth_consumer_key": creds.consumer_key,
            "oauth_nonce": secrets.token_hex(16),
            "oauth_signature_method": "HMAC-SHA256",
            "oauth_timestamp": str(int(time.time())),
            "oauth_token": creds.token_id,
            "oauth_version": "1.0",
        }
        parts = urlsplit(url)
        params = dict(oauth)
        for pair in parts.query.split("&"):
            if pair:
                key, _, value = pair.partition("=")
                params[key] = value
        # Parameters are sorted by encoded key, then encoded value, and the whole
        # normalized string is encoded again inside the signature base string.
        normalized = "&".join(
            f"{_pct(key)}={_pct(value)}" for key, value in sorted(params.items())
        )
        base = "&".join(
            [method.upper(), _pct(f"{parts.scheme}://{parts.netloc}{parts.path}"), _pct(normalized)]
        )
        key = f"{_pct(creds.consumer_secret)}&{_pct(creds.token_secret)}"
        signature = base64.b64encode(
            hmac.new(key.encode(), base.encode(), hashlib.sha256).digest()
        ).decode()
        # The realm is sent but is not part of the signature base string.
        fields = {**oauth, "oauth_signature": signature}
        rendered = ", ".join(f'{key}="{_pct(value)}"' for key, value in sorted(fields.items()))
        return f'OAuth realm="{_pct(creds.realm)}", {rendered}'

    def request(self, method: str, path: str, body: dict | None = None, **headers: str) -> requests.Response:
        creds = self.credentials
        assert creds is not None
        url = f"{creds.host}{path}"
        merged = {
            "Authorization": self._auth_header(method, url),
            "Content-Type": "application/json",
            "Accept": "application/json",
            **headers,
        }
        response = self.session.request(method, url, json=body, headers=merged, timeout=TIMEOUT)
        if response.status_code >= 400:
            try:
                detail = response.json()
            except ValueError:
                detail = response.text[:2000]
            raise NetSuiteError(
                f"{method} {path} failed with HTTP {response.status_code}",
                status=response.status_code,
                detail=detail,
            )
        return response

    # ---- queries -------------------------------------------------------------

    def suiteql(self, query: str, limit: int = 50) -> list[dict]:
        """Run a SuiteQL query and return its rows."""
        response = self.request(
            "POST", f"{SUITEQL_PATH}?limit={limit}", {"q": query}, **{"Prefer": "transient"}
        )
        return response.json().get("items", [])

    @staticmethod
    def _literal(value: str) -> str:
        """Quote a SuiteQL string literal, escaping embedded quotes."""
        return "'" + str(value).replace("'", "''") + "'"

    def find_vendor(self, name: str) -> list[dict]:
        """Look up vendors whose name resembles `name`, for mapping a new vendor."""
        term = self._literal(f"%{name.strip().upper()}%")
        return self.suiteql(
            "SELECT id, entityid, companyname FROM vendor "
            f"WHERE UPPER(companyname) LIKE {term} OR UPPER(entityid) LIKE {term}"
        )

    def find_existing_bill(self, vendor_id: str, invoice_number: str) -> dict | None:
        """Return an existing vendor bill with this reference number, if any.

        NetSuite stores a vendor's own invoice number in the bill's `tranid`
        (the Reference No. field on the form).
        """
        if not (vendor_id and invoice_number):
            return None
        rows = self.suiteql(
            "SELECT id, tranid, trandate, foreigntotal FROM transaction "
            f"WHERE type = 'VendBill' AND entity = {self._literal(vendor_id)} "
            f"AND UPPER(tranid) = {self._literal(invoice_number.strip().upper())}",
            limit=5,
        )
        return rows[0] if rows else None

    # ---- writes --------------------------------------------------------------

    def create_vendor_bill(self, payload: dict) -> str:
        """Create a vendor bill and return its internal ID.

        A successful create answers 204 with the new record's URL in `Location`.
        """
        if self.dry_run:
            return ""
        response = self.request("POST", f"{RECORD_PATH}/vendorbill", payload)
        location = response.headers.get("Location", "")
        if internal_id := location.rstrip("/").rsplit("/", 1)[-1]:
            return internal_id
        try:
            return str(response.json().get("id", ""))
        except ValueError:
            return ""

    def get_vendor_bill(self, internal_id: str) -> dict:
        return self.request("GET", f"{RECORD_PATH}/vendorbill/{internal_id}").json()


def build_vendor_bill(invoice, config, vendor_rule) -> dict:
    """Render an extracted invoice as a SuiteTalk vendor bill payload.

    The bill's amount is the invoice's current charges. Where the vendor itemised
    the work and those lines reconcile to the total, each becomes its own expense
    line so the detail survives into the GL; otherwise the bill posts as one line
    for the full amount, which is always what is owed.
    """
    amount = invoice.current_amount.value or Decimal("0")
    account = config.account_for(invoice.expense_code.value, vendor_rule)

    def dimensions() -> dict:
        fields: dict[str, Any] = {}
        department = (vendor_rule.department if vendor_rule else "") or config.department_id
        klass = (vendor_rule.klass if vendor_rule else "") or config.class_id
        location = (vendor_rule.location if vendor_rule else "") or config.location_id
        if department:
            fields["department"] = {"id": department}
        if klass:
            fields["class"] = {"id": klass}
        if location:
            fields["location"] = {"id": location}
        return fields

    lines = []
    itemised = invoice.line_items and sum(item.amount for item in invoice.line_items) == amount
    if config.post_line_items and itemised:
        for item in invoice.line_items:
            memo = item.description
            if item.service_date:
                memo = f"{item.service_date:%m/%d/%Y} {memo}"
            if item.initials:
                memo = f"{memo} ({item.initials})"
            lines.append({"account": {"id": account}, "amount": float(item.amount), "memo": memo[:999], **dimensions()})
    else:
        lines.append(
            {
                "account": {"id": account},
                "amount": float(amount),
                "memo": (invoice.memo.value or "Invoice")[:999],
                **dimensions(),
            }
        )

    payload: dict[str, Any] = {
        "entity": {"id": vendor_rule.netsuite_vendor_id if vendor_rule else ""},
        "tranId": invoice.invoice_number.value or "",
        "tranDate": invoice.invoice_date.value.isoformat() if invoice.invoice_date.value else None,
        "memo": (invoice.memo.value or f"Invoice {invoice.invoice_number.value or ''}").strip()[:999],
        "expense": {"items": lines},
        "approvalStatus": {"id": config.approval_status},
    }
    if invoice.due_date.value:
        payload["dueDate"] = invoice.due_date.value.isoformat()
    if config.subsidiary_id:
        payload["subsidiary"] = {"id": config.subsidiary_id}
    if config.currency_id:
        payload["currency"] = {"id": config.currency_id}
    if config.custom_form_id:
        payload["customForm"] = {"id": config.custom_form_id}
    return {key: value for key, value in payload.items() if value is not None}
