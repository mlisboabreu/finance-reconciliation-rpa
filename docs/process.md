# Process definition: daily invoice / bank reconciliation

A short process document (what a robot developer writes before automating a routine).

## The manual routine being automated

Every day someone in finance (simulated here):
1. receives invoice files exported from the ERP and the bank statement as CSV,
2. copies them into a spreadsheet and checks them by eye,
3. matches each payment to an invoice by its reference,
4. builds a summary of what is paid, partially paid, overpaid, overdue or pending,
5. lists payments that match nothing, and unusually large invoices.

## Inputs and outputs

| | File | Columns |
|---|---|---|
| In | `inbox/invoices_*.csv` | `invoice_number, supplier, issue_date, due_date, amount` |
| In | `inbox/bank_*.csv` | `payment_date, reference, amount, description` |
| Out | `reports/reconciliation_<run_date>.xlsx` | sheets: Summary, Reconciliation, Orphan payments, Unusual invoices, Rejected rows, Files |
| Out | `reports/run_summary.json` | counts, status, report name (for a monitoring job or an e-mail step) |
| Out | `logs/rpa.log` | one line per event, every line has the run id |
| Out | `archive/<run_date>/`, `quarantine/` | processed files / problem files with a `.reason.txt` |

Formats: dates `YYYY-MM-DD`; amounts `1234.56` or `1234,56` (no thousands separator, that would be ambiguous).

## Flow

```mermaid
flowchart TD
    A[Start run, take lock] --> B[List *.csv in inbox]
    B --> C{Next file}
    C -->|none left| H[Reconcile with SQL and build Excel report]
    C --> D{Readable, known name, right columns?}
    D -->|no| Q[Move to quarantine + reason file]
    D -->|yes| E{Same content already loaded?}
    E -->|yes| F[Archive as .duplicate]
    E -->|no| G[Validate each row, load valid rows, store rejects - one transaction]
    G --> I[Archive file]
    Q --> C
    F --> C
    I --> C
    H --> J[Write run_summary.json, release lock, exit code]
```

## Reconciliation rules

| Status | Rule |
|---|---|
| paid | sum of payments = invoice amount |
| partial | 0 < sum of payments < amount |
| overpaid | sum of payments > amount |
| overdue | no payment and due date before the run date |
| pending | no payment and due date on/after the run date |

Payments whose reference matches no invoice are listed separately. An invoice is "unusual" when its amount is more than 3 times
the median of its supplier (needs at least 4 invoices from that supplier). This is plain statistics, not machine learning.

## Exceptions and what the robot does

| Situation | Behaviour |
|---|---|
| Bad row (date, amount, empty field, wrong column count) | row stored in `rejects` with line number and reason; the rest of the file is loaded |
| Same `invoice_number` again, same data | row rejected as duplicate (harmless) |
| Same `invoice_number`, different data | row rejected, existing invoice is NOT overwritten (a person must decide) |
| File missing columns / empty / not UTF-8 / unknown name | whole file to `quarantine/` with reason; other files continue |
| Same file content dropped twice | second copy archived as `.duplicate`, nothing loaded twice |
| File locked by another program | 3 attempts with growing wait, then quarantine |
| Unexpected error while loading a file | that file's database changes are rolled back, file quarantined, other files continue |
| Another run already active (lock file) | exits with code 2 without touching anything |
| Fatal error | run marked `failed`, exit code 2, traceback in the log |

Exit codes: `0` clean, `1` finished with rejected rows or quarantined files, `2` fatal or already running.
A scheduler can alert on anything that is not 0.
