# Finance Reconciliation RPA (Python)

A small automation ("robot") for a daily finance routine: it picks up invoice and bank-statement CSV files from a folder,
validates and loads them into a SQL database, reconciles payments against invoices, and produces an **Excel report**,
with **logs, error handling and exit codes** so a scheduler can monitor it.

Built as a portfolio project for junior automation/RPA roles (Python, SQL, Excel, financial routines).
The process is documented in [docs/process.md](docs/process.md).

## What it does

```
inbox/*.csv ──> validate rows ──> SQLite (SQL) ──> reconcile (SQL) ──> reports/reconciliation_<date>.xlsx
     │               │                                                  reports/run_summary.json
     │               └─ bad rows ──> table `rejects` (+ sheet in the report)
     └─ bad files ──> quarantine/ (+ reason file);  good files ──> archive/<date>/
```

- Per-row validation (dates, amounts, empty fields, duplicates) with line numbers and reasons
- One database transaction per file: a crash in the middle leaves no half-loaded file
- Re-running is safe: files are identified by content hash; the same file is never loaded twice
- Locked files are retried, then quarantined; a lock file prevents two robots running at once
- Reconciliation in SQL: paid, partial, overpaid, overdue, pending; payments without invoice; unusually large invoices
- Excel report (openpyxl) whose Summary sheet is made of formulas (`COUNTIF`, `SUMIF`, `SUM`)
- Logging to console and rotating file, every line with a run id; exit code `0` clean / `1` warnings / `2` fatal

## Run it

Python 3.12+ (tested on 3.12 in Docker and 3.14 on Windows).

```bash
pip install -r requirements.txt
python scripts/make_sample_data.py workspace          # fake CSV files, with deliberate problems
python -m rpa --workdir workspace --run-date 2026-12-24
```

The sample data makes the robot finish with exit code `1` (3 rejected rows and 1 quarantined file). Look at
`workspace/reports/reconciliation_2026-12-24.xlsx`, `workspace/logs/rpa.log` and `workspace/quarantine/`.
Without `--run-date`, today's date is used to decide what is overdue.

With Docker only:

```bash
docker build -t finance-rpa .
docker run --rm -v "$PWD/workspace:/work" finance-rpa python scripts/make_sample_data.py /work
docker run --rm -v "$PWD/workspace:/work" finance-rpa
docker run --rm finance-rpa python -m pytest -q       # tests
```

### Scheduling

The robot is a normal command, so any scheduler can run it: Windows Task Scheduler, cron
(`0 7 * * 1-5 cd /path && python -m rpa --workdir /data`), or a CI schedule. Alert on exit code other than 0.
*Scheduling itself was not set up or tested here.*

## Files

```
rpa/            runner (flow, exit codes), ingest (files and rows), validate, analysis, report (Excel), logsetup
sql/            schema.sql, reconcile.sql, orphan_payments.sql, outliers.sql, audit_queries.sql (documented)
tests/          pytest: validation, analysis, end to end robot behaviour
docs/           process.md (flow, rules, exceptions), agile.md
scripts/        make_sample_data.py
```

## Tests

`python -m pytest -q` runs 42 tests, among them: every reconciliation status and the due-date boundary, row rejects with line
numbers, duplicate files, a simulated crash in the middle of a file, a locked file (retry then success / quarantine),
the lock file, exact cent arithmetic, and the structure of the Excel workbook.

## Honest limits

- **No RPA product** (UiPath, Power Automate, IBM RPA, Automation Anywhere). The same process is written in Python.
  The logic (validation, exceptions, queue of files, logging) maps to what those tools do, but I did not build or run
  anything in them.
- **No GUI/desktop automation and no real ERP or bank**: inputs are CSV files in a folder. The data is fake.
- **No AI or machine-learning step.** The "unusual invoice" check is a simple median rule, not a model.
- Excel formulas were checked by reading the workbook with openpyxl (formula text and cell values), **not** opened or calculated in Excel.
- SQLite keeps it simple; a production robot would likely use a server database. No e-mail/Teams notification is sent
  (the JSON summary and exit code are the hooks for that).
- The GitHub Actions workflow was written but not yet observed running on GitHub.
- No Power BI or dashboards here (see my separate analytics project for that).
