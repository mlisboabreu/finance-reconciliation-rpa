import json
import sqlite3
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

from rpa import ingest
from rpa.runner import run

INVOICES = """invoice_number,supplier,issue_date,due_date,amount
INV-1,Acme,2026-11-01,2026-12-01,100.00
INV-2,Acme,2026-11-01,2026-12-01,200.00
INV-3,Acme,2026-11-01,2026-12-01,300.00
INV-4,Acme,2026-11-01,2026-12-01,400.00
INV-5,Acme,2026-11-01,2027-01-30,500.00
INV-6,Acme,2026-11-01,2026-12-01,50,5
INV-1,Acme,2026-11-01,2026-12-01,100.00
INV-7,Acme,2026-99-01,2026-12-01,10.00
"""
BANK = """payment_date,reference,amount,description
2026-12-02,INV-1,100.00,full
2026-12-02,INV-2,50.00,half
2026-12-03,INV-2,50.00,another quarter
2026-12-02,INV-3,350.00,too much
2026-12-04,INV-9999,12.34,unknown
"""
RUN_DATE = "2026-12-24"


def write(work: Path, name: str, text: str):
    inbox = work / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    (inbox / name).write_text(text, encoding="utf-8")


@pytest.fixture
def work(tmp_path):
    return tmp_path / "w"


def rows(work, sql, *args):
    conn = sqlite3.connect(work / "data" / "rpa.db")
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def go(work):
    return run(work, RUN_DATE, wait=0)


def test_full_run_status_counts_and_exit_code(work):
    write(work, "invoices_a.csv", INVOICES)
    write(work, "bank_a.csv", BANK)
    assert go(work) == 1  # finished, but with rejected rows
    summary = json.loads((work / "reports" / "run_summary.json").read_text())
    # INV-1 paid; INV-2 partial (100 of 200); INV-3 overpaid; INV-4 overdue; INV-5 pending (due 2027)
    assert summary["invoice_status"] == {"paid": 1, "partial": 1, "overpaid": 1, "overdue": 1, "pending": 1}
    assert summary["orphan_payments"] == 1
    assert summary["rows_ok"] == 5 + 5
    assert summary["rows_rejected"] == 3  # wrong column count, duplicate of INV-1 (same data), impossible date
    assert summary["status"] == "warnings"


def test_rejects_have_line_numbers_and_reasons(work):
    write(work, "invoices_a.csv", INVOICES)
    go(work)
    got = {(r[0], r[1]): r[2] for r in rows(work, "SELECT file_name, line_no, reason FROM rejects")}
    assert "different number of columns" in got[("invoices_a.csv", 7)]
    assert "duplicate invoice_number (same data" in got[("invoices_a.csv", 8)]
    assert "invalid date" in got[("invoices_a.csv", 9)]


def test_different_data_for_same_invoice_number_is_rejected_not_overwritten(work):
    write(work, "invoices_a.csv", INVOICES)
    go(work)
    write(work, "invoices_b.csv", "invoice_number,supplier,issue_date,due_date,amount\nINV-1,Acme,2026-11-01,2026-12-01,999.00\n")
    go(work)
    assert rows(work, "SELECT amount_cents FROM invoices WHERE invoice_number='INV-1'") == [(10000,)]
    assert "different data" in rows(work, "SELECT reason FROM rejects ORDER BY id DESC LIMIT 1")[0][0]


def test_same_file_twice_is_not_loaded_twice(work):
    write(work, "bank_a.csv", BANK)
    go(work)
    write(work, "bank_copy.csv", BANK)  # same content, different name
    assert go(work) == 0
    assert rows(work, "SELECT COUNT(*) FROM payments") == [(5,)]
    assert list((work / "archive" / RUN_DATE).glob("*.duplicate"))


def test_broken_file_goes_to_quarantine_and_others_continue(work):
    write(work, "invoices_ok.csv", "invoice_number,supplier,issue_date,due_date,amount\nINV-1,Acme,2026-11-01,2026-12-01,10.00\n")
    write(work, "invoices_bad.csv", "invoice_number,supplier\nINV-2,Acme\n")
    write(work, "bank_empty.csv", "payment_date,reference,amount,description\n")
    write(work, "notes.csv", "whatever\n1\n")
    assert go(work) == 1
    assert rows(work, "SELECT invoice_number FROM invoices") == [("INV-1",)]
    names = sorted(p.name.split("_", 1)[1] for p in (work / "quarantine").glob("*.csv"))
    assert names == ["bank_empty.csv", "invoices_bad.csv", "notes.csv"]
    reasons = "".join(p.read_text() for p in (work / "quarantine").glob("*.reason.txt"))
    assert "missing columns" in reasons and "no data rows" in reasons and "unknown file name" in reasons
    assert not list((work / "inbox").glob("*.csv"))


def test_binary_file_is_quarantined(work):
    (work / "inbox").mkdir(parents=True)
    (work / "inbox" / "invoices_x.csv").write_bytes(b"\xff\xfe\x00bad")
    assert go(work) == 1
    assert "not UTF-8" in next((work / "quarantine").glob("*.reason.txt")).read_text()


def test_clean_run_exit_zero_and_no_inbox_is_fine(work):
    assert go(work) == 0  # nothing to do is not an error
    write(work, "invoices_a.csv", "invoice_number,supplier,issue_date,due_date,amount\nINV-1,Acme,2026-11-01,2026-12-01,10.00\n")
    assert go(work) == 0
    assert rows(work, "SELECT status FROM runs ORDER BY started_at DESC, rowid DESC LIMIT 1") == [("success",)]


def test_failed_transaction_leaves_no_partial_file(work, monkeypatch):
    """If something blows up in the middle of a file, nothing from that file stays in the database."""
    write(work, "invoices_a.csv", INVOICES)
    real = ingest.validate.invoice_row
    calls = {"n": 0}

    def boom(row):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("simulated crash")
        return real(row)

    monkeypatch.setattr(ingest.validate, "invoice_row", boom)
    assert go(work) == 1
    assert rows(work, "SELECT COUNT(*) FROM invoices") == [(0,)]
    assert rows(work, "SELECT COUNT(*) FROM processed_files") == [(0,)]
    assert "simulated crash" in next((work / "quarantine").glob("*.reason.txt")).read_text()


def test_locked_file_is_retried_then_quarantined(work, monkeypatch):
    write(work, "bank_a.csv", BANK)
    attempts = {"n": 0}
    original = Path.read_bytes

    def locked(self):
        if self.name == "bank_a.csv":
            attempts["n"] += 1
            raise PermissionError("locked")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", locked)
    assert go(work) == 1
    assert attempts["n"] == 3
    assert "locked" in next((work / "quarantine").glob("*.reason.txt")).read_text()


def test_locked_file_succeeds_on_second_try(work, monkeypatch):
    write(work, "bank_a.csv", BANK)
    attempts = {"n": 0}
    original = Path.read_bytes

    def flaky(self):
        if self.name == "bank_a.csv":
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise PermissionError("locked")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", flaky)
    assert go(work) == 0
    assert attempts["n"] == 2
    assert rows(work, "SELECT COUNT(*) FROM payments") == [(5,)]


def test_second_robot_is_refused_while_lock_exists(work):
    work.mkdir(parents=True)
    (work / ".lock").write_text("other")
    assert go(work) == 2
    assert (work / ".lock").exists()  # we must not delete somebody else's lock


def test_lock_removed_after_run(work):
    go(work)
    assert not (work / ".lock").exists()


def test_excel_report_values_and_formulas(work):
    write(work, "invoices_a.csv", INVOICES)
    write(work, "bank_a.csv", BANK)
    go(work)
    wb = load_workbook(work / "reports" / f"reconciliation_{RUN_DATE}.xlsx")
    assert wb.sheetnames == ["Summary", "Reconciliation", "Orphan payments", "Unusual invoices", "Rejected rows", "Files"]
    rec = wb["Reconciliation"]
    table = {r[0].value: [c.value for c in r] for r in rec.iter_rows(min_row=2)}
    assert table["INV-2"][4:7] == [200.0, 100.0, "partial"]
    assert table["INV-2"][7] == "=E3-F3"
    s = wb["Summary"]
    assert s["B4"].value.startswith("=COUNTIF(Reconciliation!")
    assert s["B9"].value == "=SUM(B4:B8)"
    assert s["B11"].value == 1  # orphan payments
    assert [c.value for c in wb["Orphan payments"][2]][:3] == ["2026-12-04", "INV-9999", 12.34]
    assert wb["Rejected rows"].max_row == 4  # header + 3 rejects


def test_cli_rejects_bad_run_date(capsys):
    from rpa.runner import main
    assert main(["--run-date", "24/12/2026"]) == 2
    assert "YYYY-MM-DD" in capsys.readouterr().err


def test_money_uses_exact_cents(work):
    write(work, "invoices_a.csv", "invoice_number,supplier,issue_date,due_date,amount\nA,S,2026-11-01,2026-12-01,0.10\nB,S,2026-11-01,2026-12-01,0.20\n")
    write(work, "bank_a.csv", "payment_date,reference,amount,description\n2026-12-02,A,0.1,x\n2026-12-02,B,0,20,x\n2026-12-02,B,0.20,x\n")
    go(work)
    assert rows(work, "SELECT SUM(amount_cents) FROM invoices") == [(30,)]
    assert rows(work, "SELECT SUM(amount_cents) FROM payments") == [(30,)]


def test_due_date_boundary_today_is_pending_yesterday_is_overdue(work):
    write(work, "invoices_a.csv",
          "invoice_number,supplier,issue_date,due_date,amount\n"
          "TODAY,S,2026-11-01,2026-12-24,10.00\n"
          "YESTERDAY,S,2026-11-01,2026-12-23,10.00\n")
    go(work)
    wb = load_workbook(work / "reports" / f"reconciliation_{RUN_DATE}.xlsx")
    status = {r[0].value: r[6].value for r in wb["Reconciliation"].iter_rows(min_row=2)}
    assert status == {"TODAY": "pending", "YESTERDAY": "overdue"}
