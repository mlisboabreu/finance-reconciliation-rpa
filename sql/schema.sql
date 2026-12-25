-- SQLite schema. Money is stored in cents (integers) to avoid rounding errors.
CREATE TABLE IF NOT EXISTS runs (
    run_id       TEXT PRIMARY KEY,
    run_date     TEXT NOT NULL,
    started_at   TEXT NOT NULL,
    finished_at  TEXT,
    status       TEXT NOT NULL DEFAULT 'running'  -- running | success | warnings | failed
);

CREATE TABLE IF NOT EXISTS processed_files (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    sha256        TEXT NOT NULL UNIQUE,           -- same content is never loaded twice
    kind          TEXT NOT NULL CHECK (kind IN ('invoices', 'bank')),
    rows_ok       INTEGER NOT NULL,
    rows_rejected INTEGER NOT NULL,
    run_id        TEXT NOT NULL REFERENCES runs(run_id),
    processed_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS invoices (
    id             INTEGER PRIMARY KEY,
    invoice_number TEXT NOT NULL UNIQUE,
    supplier       TEXT NOT NULL,
    issue_date     TEXT NOT NULL,
    due_date       TEXT NOT NULL,
    amount_cents   INTEGER NOT NULL CHECK (amount_cents > 0),
    file_id        INTEGER NOT NULL REFERENCES processed_files(id)
);

CREATE TABLE IF NOT EXISTS payments (
    id            INTEGER PRIMARY KEY,
    payment_date  TEXT NOT NULL,
    reference     TEXT NOT NULL,                  -- should match an invoice_number
    amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0),
    description   TEXT NOT NULL,
    file_id       INTEGER NOT NULL REFERENCES processed_files(id),
    line_no       INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_payments_reference ON payments(reference);

CREATE TABLE IF NOT EXISTS rejects (
    id        INTEGER PRIMARY KEY,
    run_id    TEXT NOT NULL REFERENCES runs(run_id),
    file_name TEXT NOT NULL,
    line_no   INTEGER NOT NULL,
    reason    TEXT NOT NULL,
    raw       TEXT NOT NULL
);
