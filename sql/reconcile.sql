-- One row per invoice with the total paid and a status. Parameter: :run_date (YYYY-MM-DD).
--   paid      total paid = invoice amount
--   partial   0 < total paid < amount
--   overpaid  total paid > amount
--   overdue   nothing paid and due_date < run_date
--   pending   nothing paid and due_date >= run_date
SELECT
    i.invoice_number,
    i.supplier,
    i.issue_date,
    i.due_date,
    i.amount_cents,
    COALESCE(p.paid_cents, 0) AS paid_cents,
    CASE
        WHEN COALESCE(p.paid_cents, 0) = i.amount_cents THEN 'paid'
        WHEN COALESCE(p.paid_cents, 0) > i.amount_cents THEN 'overpaid'
        WHEN COALESCE(p.paid_cents, 0) > 0              THEN 'partial'
        WHEN i.due_date < :run_date                     THEN 'overdue'
        ELSE 'pending'
    END AS status
FROM invoices i
LEFT JOIN (
    SELECT reference, SUM(amount_cents) AS paid_cents
    FROM payments
    GROUP BY reference
) p ON p.reference = i.invoice_number
ORDER BY i.due_date, i.invoice_number;
