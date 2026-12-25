-- Invoices much larger than usual for the same supplier: amount > 3x the supplier's median.
-- SQLite has no MEDIAN, so the median is computed in Python (rpa/analysis.py); this query only feeds it.
SELECT invoice_number, supplier, amount_cents FROM invoices ORDER BY supplier, invoice_number;
