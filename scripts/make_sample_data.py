"""Writes demo CSV files into <workdir>/inbox (fake data, fixed seed). Includes deliberate problems for the robot to handle.

Usage: python scripts/make_sample_data.py [workdir]
"""
import csv
import random
import sys
from pathlib import Path

work = Path(sys.argv[1] if len(sys.argv) > 1 else "workspace")
inbox = work / "inbox"
inbox.mkdir(parents=True, exist_ok=True)
rnd = random.Random(42)
suppliers = ["Acme Office", "Blue Logistics", "CleanCo", "Delta Print"]

invoices = []
n = 1
for s in suppliers:
    for k in range(5):
        amount = round(rnd.uniform(200, 900), 2)
        issue_day = rnd.randint(1, 20)
        invoices.append([f"INV-{n:04d}", s, f"2026-11-{issue_day:02d}", f"2026-12-{issue_day:02d}", f"{amount:.2f}"])
        n += 1
invoices.append(["INV-0099", "CleanCo", "2026-12-02", "2026-12-30", "9800.00"])  # unusually large for this supplier
bad_rows = [
    ["INV-0100", "Delta Print", "2026-13-40", "2026-12-30", "100.00"],  # impossible date
    ["INV-0101", "Delta Print", "2026-12-01", "2026-12-30", "-50.00"],  # negative amount
    ["INV-0001", "Acme Office", "2026-11-01", "2026-12-01", "1.00"],    # same number, different data
]
with (inbox / "invoices_2026-12.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["invoice_number", "supplier", "issue_date", "due_date", "amount"])
    w.writerows(invoices + bad_rows)

payments = []
for i, inv in enumerate(invoices[:12]):
    payments.append(["2026-12-05", inv[0], inv[4], f"TRANSFER {inv[1]}"])             # exact payments
partial = invoices[12]
payments.append(["2026-12-06", partial[0], f"{float(partial[4]) / 2:.2f}", "PARTIAL PAYMENT"])
over = invoices[13]
payments.append(["2026-12-07", over[0], f"{float(over[4]) + 10:.2f}", "PAID WITH EXTRA"])
payments.append(["2026-12-08", "INV-7777", "123.45", "UNKNOWN REFERENCE"])             # no matching invoice
with (inbox / "bank_2026-12.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["payment_date", "reference", "amount", "description"])
    w.writerows(payments)

# A broken file: a column is missing, so the robot must quarantine it instead of crashing.
(inbox / "invoices_broken.csv").write_text("invoice_number,supplier,amount\nINV-5000,X,10.00\n", encoding="utf-8")
print(f"sample files written to {inbox}")
