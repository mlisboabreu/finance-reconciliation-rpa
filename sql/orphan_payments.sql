-- Payments whose reference does not match any invoice (needs manual follow-up).
SELECT p.payment_date, p.reference, p.amount_cents, p.description
FROM payments p
LEFT JOIN invoices i ON i.invoice_number = p.reference
WHERE i.id IS NULL
ORDER BY p.payment_date, p.reference;
