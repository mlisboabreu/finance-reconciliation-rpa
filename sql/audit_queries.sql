-- Queries for whoever investigates a run. Run with: sqlite3 workspace/data/rpa.db < sql/audit_queries.sql
-- (or with Python's sqlite3 module if the sqlite3 program is not installed).

-- 1. What did each run do, and how did it end?
SELECT run_id, run_date, status, started_at, finished_at FROM runs ORDER BY started_at DESC;

-- 2. Which files were loaded, and how many rows were accepted or rejected?
SELECT name, kind, rows_ok, rows_rejected, processed_at FROM processed_files ORDER BY id;

-- 3. Why were rows rejected? (count per reason)
SELECT substr(reason, 1, 60) AS reason, COUNT(*) AS rows FROM rejects GROUP BY reason ORDER BY rows DESC;

-- 4. Money still to receive/pay per supplier, in currency units (only invoices with a positive open balance)
SELECT i.supplier,
       COUNT(*) AS invoices,
       SUM(i.amount_cents - COALESCE(p.paid_cents, 0)) / 100.0 AS open_balance
FROM invoices i
LEFT JOIN (SELECT reference, SUM(amount_cents) AS paid_cents FROM payments GROUP BY reference) p
       ON p.reference = i.invoice_number
WHERE i.amount_cents > COALESCE(p.paid_cents, 0)
GROUP BY i.supplier
ORDER BY open_balance DESC;

-- 5. Invoices paid more than once (more than one bank line for the same reference)
SELECT reference, COUNT(*) AS bank_lines, SUM(amount_cents) / 100.0 AS total_paid
FROM payments
GROUP BY reference
HAVING COUNT(*) > 1;
