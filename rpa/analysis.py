"""Simple, explainable anomaly check (plain statistics, not machine learning)."""
import statistics
from collections import defaultdict

MIN_INVOICES = 4   # fewer invoices than this: not enough history to call anything unusual
FACTOR = 3         # unusual = amount above FACTOR x the supplier's median


def find_outliers(rows):
    """rows: (invoice_number, supplier, amount_cents). Returns a list of dicts."""
    by_supplier = defaultdict(list)
    for number, supplier, cents in rows:
        by_supplier[supplier].append((number, cents))
    found = []
    for supplier, items in by_supplier.items():
        if len(items) < MIN_INVOICES:
            continue
        median = statistics.median(c for _, c in items)
        for number, cents in items:
            if cents > FACTOR * median:
                found.append({"invoice_number": number, "supplier": supplier, "amount_cents": cents, "supplier_median_cents": int(median)})
    return sorted(found, key=lambda d: d["invoice_number"])
