"""Reads one CSV file from the inbox and loads it into SQLite. Never raises for bad *rows*; raises FileProblem for bad *files*."""
import csv
import hashlib
import io
import logging
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

from . import validate

log = logging.getLogger("rpa")


class FileProblem(Exception):
    """The whole file cannot be used (unreadable, wrong columns, empty). It goes to quarantine."""


def kind_of(path: Path):
    n = path.name.lower()
    if n.startswith("invoices_"):
        return "invoices"
    if n.startswith("bank_"):
        return "bank"
    return None


def read_bytes_with_retry(path: Path, attempts: int = 3, wait: float = 0.5) -> bytes:
    """A file can be locked for a moment (e.g. still being written or open in Excel). Try a few times."""
    for i in range(1, attempts + 1):
        try:
            return path.read_bytes()
        except PermissionError:
            if i == attempts:
                raise FileProblem(f"file is locked or not readable after {attempts} attempts") from None
            log.warning("%s is locked, retry %d/%d", path.name, i, attempts)
            time.sleep(wait * i)
        except OSError as e:
            raise FileProblem(f"cannot read file: {e}") from None
    raise AssertionError("unreachable")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_file(conn: sqlite3.Connection, path: Path, run_id: str, wait: float = 0.5) -> dict:
    kind = kind_of(path)
    if kind is None:
        raise FileProblem("unknown file name (expected invoices_*.csv or bank_*.csv)")
    raw = read_bytes_with_retry(path, wait=wait)
    digest = hashlib.sha256(raw).hexdigest()
    if conn.execute("SELECT 1 FROM processed_files WHERE sha256 = ?", (digest,)).fetchone():
        return {"kind": kind, "skipped": True, "ok": 0, "rejected": 0}

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise FileProblem("file is not UTF-8 text") from None
    reader = csv.DictReader(io.StringIO(text))
    expected = validate.INVOICE_COLUMNS if kind == "invoices" else validate.BANK_COLUMNS
    if reader.fieldnames is None:
        raise FileProblem("file is empty")
    missing = [c for c in expected if c not in reader.fieldnames]
    if missing:
        raise FileProblem(f"missing columns: {', '.join(missing)}")

    ok = rejected = 0
    with conn:  # one transaction per file: either the whole file is recorded or nothing is
        cur = conn.execute(
            "INSERT INTO processed_files (name, sha256, kind, rows_ok, rows_rejected, run_id, processed_at) VALUES (?,?,?,0,0,?,?)",
            (path.name, digest, kind, run_id, _now()),
        )
        file_id = cur.lastrowid
        for row in reader:
            line_no = reader.line_num
            if None in row or any(v is None for v in row.values()):
                err, clean = "row has a different number of columns than the header", None
            elif kind == "invoices":
                clean, err = validate.invoice_row(row)
            else:
                clean, err = validate.bank_row(row)
            if err is None and kind == "invoices":
                existing = conn.execute(
                    "SELECT supplier, issue_date, due_date, amount_cents FROM invoices WHERE invoice_number = ?",
                    (clean["invoice_number"],),
                ).fetchone()
                if existing:
                    same = existing == (clean["supplier"], clean["issue_date"], clean["due_date"], clean["amount_cents"])
                    err = "duplicate invoice_number (same data, already loaded)" if same else "duplicate invoice_number with different data"
            if err is not None:
                rejected += 1
                conn.execute(
                    "INSERT INTO rejects (run_id, file_name, line_no, reason, raw) VALUES (?,?,?,?,?)",
                    (run_id, path.name, line_no, err, str(row)[:500]),
                )
                log.warning("%s line %d rejected: %s", path.name, line_no, err)
                continue
            if kind == "invoices":
                conn.execute(
                    "INSERT INTO invoices (invoice_number, supplier, issue_date, due_date, amount_cents, file_id) VALUES (?,?,?,?,?,?)",
                    (clean["invoice_number"], clean["supplier"], clean["issue_date"], clean["due_date"], clean["amount_cents"], file_id),
                )
            else:
                conn.execute(
                    "INSERT INTO payments (payment_date, reference, amount_cents, description, file_id, line_no) VALUES (?,?,?,?,?,?)",
                    (clean["payment_date"], clean["reference"], clean["amount_cents"], clean["description"], file_id, line_no),
                )
            ok += 1
        if ok == 0 and rejected == 0:
            raise FileProblem("file has a header but no data rows")
        conn.execute("UPDATE processed_files SET rows_ok = ?, rows_rejected = ? WHERE id = ?", (ok, rejected, file_id))
    return {"kind": kind, "skipped": False, "ok": ok, "rejected": rejected}
