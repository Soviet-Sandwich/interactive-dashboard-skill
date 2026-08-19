"""Request signing and folder scanning."""

import re
import time
from pathlib import Path
from urllib.parse import unquote

import pytest
from conftest import STATEMENT as FIXTURE

from invoice_sync import watcher
from invoice_sync.netsuite import Credentials, NetSuiteClient, NetSuiteError

CREDS = Credentials("1234567_SB1", "ck+key/1", "cs~secret 2", "tok id", "tok/secret+3")


def header(url: str, method: str = "POST") -> dict[str, str]:
    raw = NetSuiteClient(CREDS, dry_run=True)._auth_header(method, url)
    return dict(re.findall(r'(\w+)="([^"]*)"', raw))


def test_rest_host_and_realm_follow_netsuite_account_id_rules():
    assert CREDS.host == "https://1234567-sb1.suitetalk.api.netsuite.com"
    assert CREDS.realm == "1234567_SB1"


def test_signature_matches_a_reference_oauth_implementation():
    """Cross-check against oauthlib: a wrong signature is opaque to debug in production."""
    oauthlib = pytest.importorskip("oauthlib.oauth1")
    url = f"{CREDS.host}/services/rest/query/v1/suiteql?limit=50&offset=10"
    mine = header(url)

    client = oauthlib.Client(
        CREDS.consumer_key,
        client_secret=CREDS.consumer_secret,
        resource_owner_key=CREDS.token_id,
        resource_owner_secret=CREDS.token_secret,
        signature_method=oauthlib.SIGNATURE_HMAC_SHA256,
        signature_type=oauthlib.SIGNATURE_TYPE_AUTH_HEADER,
        realm=CREDS.realm,
        nonce=mine["oauth_nonce"],
        timestamp=mine["oauth_timestamp"],
    )
    _, headers, _ = client.sign(url, http_method="POST", headers={"Content-Type": "application/json"})
    reference = dict(re.findall(r'(\w+)="([^"]*)"', headers["Authorization"]))
    assert unquote(mine["oauth_signature"]) == unquote(reference["oauth_signature"])


def test_query_parameters_are_part_of_the_signature():
    base = f"{CREDS.host}/services/rest/query/v1/suiteql"
    assert header(base)["oauth_signature"] != header(f"{base}?limit=50")["oauth_signature"]


def test_signing_uses_sha256_and_declares_it():
    assert header(f"{CREDS.host}/x")["oauth_signature_method"] == "HMAC-SHA256"


def test_missing_credentials_are_reported_by_name(monkeypatch):
    for name in ("NETSUITE_ACCOUNT_ID", "NETSUITE_CONSUMER_KEY", "NETSUITE_CONSUMER_SECRET",
                 "NETSUITE_TOKEN_ID", "NETSUITE_TOKEN_SECRET"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(NetSuiteError, match="NETSUITE_CONSUMER_KEY"):
        Credentials.from_env()


def test_suiteql_literals_are_escaped():
    """Invoice numbers come off a PDF; they do not get to terminate a query."""
    assert NetSuiteClient._literal("48123' OR 1=1--") == "'48123'' OR 1=1--'"


# ---- watcher ---------------------------------------------------------------


def test_scan_finds_pdfs_and_skips_partial_downloads(tmp_path):
    for name in ("a.pdf", "b.PDF", "c.pdf.crdownload", "~$draft.pdf", ".hidden.pdf", "notes.txt"):
        (tmp_path / name).write_bytes(b"x")
    old = time.time() - 3600
    for path in tmp_path.iterdir():
        import os
        os.utime(path, (old, old))
    found = {path.name for path in watcher.scan(tmp_path, ["*.pdf", "*.PDF"], settle_seconds=15)}
    assert found == {"a.pdf", "b.PDF"}


def test_scan_leaves_a_file_that_is_still_being_written(tmp_path):
    (tmp_path / "arriving.pdf").write_bytes(b"partial")
    assert watcher.scan(tmp_path, ["*.pdf"], settle_seconds=60) == []
    assert len(watcher.scan(tmp_path, ["*.pdf"], settle_seconds=0)) == 1


def test_scan_recurses_into_subfolders(tmp_path):
    nested = tmp_path / "2026" / "08"
    nested.mkdir(parents=True)
    (nested / "inv.pdf").write_bytes(b"x")
    assert len(watcher.scan(tmp_path, ["*.pdf"], recursive=True, settle_seconds=0)) == 1
    assert watcher.scan(tmp_path, ["*.pdf"], recursive=False, settle_seconds=0) == []


def test_missing_watch_folder_is_an_explicit_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="Watch folder does not exist"):
        watcher.scan(tmp_path / "nope", ["*.pdf"])


def test_archive_never_overwrites_an_existing_file(tmp_path):
    inbox, posted = tmp_path / "in", tmp_path / "out"
    inbox.mkdir(); posted.mkdir()
    (posted / "inv.pdf").write_bytes(b"first")
    (inbox / "inv.pdf").write_bytes(b"second")
    moved = watcher.archive(inbox / "inv.pdf", posted)
    assert moved.name == "inv-1.pdf"
    assert (posted / "inv.pdf").read_bytes() == b"first"
