"""Builds the Excel report from the database. The Summary sheet uses formulas over the Reconciliation sheet."""
import sqlite3
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from . import analysis

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
STATUSES = ["paid", "partial", "overpaid", "overdue", "pending"]
MONEY = '#,##0.00'


def _sql(name: str) -> str:
    return (SQL_DIR / name).read_text(encoding="utf-8")


def fetch(conn: sqlite3.Connection, run_date: str) -> dict:
    return {
        "invoices": conn.execute(_sql("reconcile.sql"), {"run_date": run_date}).fetchall(),
        "orphans": conn.execute(_sql("orphan_payments.sql")).fetchall(),
        "outliers": analysis.find_outliers(conn.execute(_sql("outliers.sql")).fetchall()),
        "rejects": conn.execute("SELECT file_name, line_no, reason, raw FROM rejects ORDER BY id").fetchall(),
        "files": conn.execute("SELECT name, kind, rows_ok, rows_rejected, processed_at FROM processed_files ORDER BY id").fetchall(),
    }


def _sheet(wb, title, headers, rows, money_cols=()):
    ws = wb.create_sheet(title)
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append(list(r))
    for col in money_cols:
        for cell in ws[get_column_letter(col)][1:]:
            cell.number_format = MONEY
    for i, h in enumerate(headers, start=1):
        width = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:200]]) + 2
        ws.column_dimensions[get_column_letter(i)].width = min(width, 60)
    ws.freeze_panes = "A2"
    return ws


def build(data: dict, run_date: str, out: Path) -> Path:
    wb = Workbook()
    wb.remove(wb.active)

    summary = wb.create_sheet("Summary")  # filled below so the sheet is first
    rec_rows = [
        (r[0], r[1], r[2], r[3], r[4] / 100, r[5] / 100, r[6]) for r in data["invoices"]
    ]
    rec = _sheet(wb, "Reconciliation", ["invoice_number", "supplier", "issue_date", "due_date", "amount", "paid", "status"], rec_rows, money_cols=(5, 6))
    rec["H1"] = "open_balance"
    rec["H1"].font = Font(bold=True)
    for i in range(2, len(rec_rows) + 2):
        rec[f"H{i}"] = f"=E{i}-F{i}"
        rec[f"H{i}"].number_format = MONEY

    last = max(len(rec_rows) + 1, 2)
    summary.append([f"Reconciliation as of {run_date}"])
    summary["A1"].font = Font(bold=True, size=13)
    summary.append([])
    summary.append(["status", "invoices", "invoiced", "paid", "open_balance"])
    for c in summary[3]:
        c.font = Font(bold=True)
    first_row = 4
    for i, s in enumerate(STATUSES):
        r = first_row + i
        summary[f"A{r}"] = s
        summary[f"B{r}"] = f'=COUNTIF(Reconciliation!$G$2:$G${last},A{r})'
        summary[f"C{r}"] = f'=SUMIF(Reconciliation!$G$2:$G${last},A{r},Reconciliation!$E$2:$E${last})'
        summary[f"D{r}"] = f'=SUMIF(Reconciliation!$G$2:$G${last},A{r},Reconciliation!$F$2:$F${last})'
        summary[f"E{r}"] = f'=SUMIF(Reconciliation!$G$2:$G${last},A{r},Reconciliation!$H$2:$H${last})'
    total = first_row + len(STATUSES)
    summary[f"A{total}"] = "TOTAL"
    for col in "BCDE":
        summary[f"{col}{total}"] = f"=SUM({col}{first_row}:{col}{total - 1})"
    for c in summary[total]:
        c.font = Font(bold=True)
    for r in range(first_row, total + 1):
        for col in "CDE":
            summary[f"{col}{r}"].number_format = MONEY
    summary[f"A{total + 2}"] = "Payments without invoice"
    summary[f"B{total + 2}"] = len(data["orphans"])
    summary[f"A{total + 3}"] = "Unusually large invoices"
    summary[f"B{total + 3}"] = len(data["outliers"])
    summary[f"A{total + 4}"] = "Rejected rows (all runs)"
    summary[f"B{total + 4}"] = len(data["rejects"])
    summary.column_dimensions["A"].width = 28
    for col in "BCDE":
        summary.column_dimensions[col].width = 16

    _sheet(wb, "Orphan payments", ["payment_date", "reference", "amount", "description"], [(o[0], o[1], o[2] / 100, o[3]) for o in data["orphans"]], money_cols=(3,))
    _sheet(wb, "Unusual invoices", ["invoice_number", "supplier", "amount", "supplier_median"], [(o["invoice_number"], o["supplier"], o["amount_cents"] / 100, o["supplier_median_cents"] / 100) for o in data["outliers"]], money_cols=(3, 4))
    _sheet(wb, "Rejected rows", ["file", "line", "reason", "raw"], data["rejects"])
    _sheet(wb, "Files", ["file", "kind", "rows_ok", "rows_rejected", "processed_at"], data["files"])

    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
