"""The robot: process every CSV in inbox/, reconcile, write the report, report the result with an exit code.

Exit codes: 0 = clean run, 1 = finished but with rejected rows or quarantined files, 2 = fatal error / another run active.
"""
import argparse
import json
import logging
import os
import shutil
import sqlite3
import sys
import traceback
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from . import ingest, logsetup, report

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"


def _move(src: Path, dest_dir: Path, suffix: str = "") -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%H%M%S")
    dest = dest_dir / f"{stamp}_{src.name}{suffix}"
    shutil.move(str(src), str(dest))
    return dest


def process_inbox(conn, inbox: Path, archive: Path, quarantine: Path, run_id: str, run_date: str, wait: float, log) -> dict:
    stats = {"files_ok": 0, "files_skipped": 0, "files_quarantined": 0, "rows_ok": 0, "rows_rejected": 0}
    files = sorted(p for p in inbox.glob("*.csv") if p.is_file())
    # invoices first, so payments are loaded after the invoices they refer to (order does not change the result, only the log)
    files.sort(key=lambda p: (ingest.kind_of(p) != "invoices", p.name))
    log.info("found %d csv file(s) in %s", len(files), inbox)
    for path in files:
        try:
            result = ingest.load_file(conn, path, run_id, wait=wait)
        except ingest.FileProblem as e:
            log.error("%s -> quarantine: %s", path.name, e)
            dest = _move(path, quarantine)
            dest.with_name(dest.name + ".reason.txt").write_text(str(e) + "\n", encoding="utf-8")
            stats["files_quarantined"] += 1
            continue
        except Exception as e:  # a bug or an unexpected database error must not stop the other files
            log.error("%s -> quarantine, unexpected error: %s\n%s", path.name, e, traceback.format_exc())
            dest = _move(path, quarantine)
            dest.with_name(dest.name + ".reason.txt").write_text(f"unexpected error: {e}\n", encoding="utf-8")
            stats["files_quarantined"] += 1
            continue
        if result["skipped"]:
            log.warning("%s already processed (same content), archived as duplicate", path.name)
            _move(path, archive / run_date, ".duplicate")
            stats["files_skipped"] += 1
            continue
        log.info("%s loaded: %d ok, %d rejected", path.name, result["ok"], result["rejected"])
        _move(path, archive / run_date)
        stats["files_ok"] += 1
        stats["rows_ok"] += result["ok"]
        stats["rows_rejected"] += result["rejected"]
    return stats


def run(workdir: Path, run_date: str, wait: float = 0.5) -> int:
    dirs = {n: workdir / n for n in ("inbox", "archive", "quarantine", "reports", "logs", "data")}
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    log = logsetup.setup(dirs["logs"], run_id)

    lock = workdir / ".lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, run_id.encode())
        os.close(fd)
    except FileExistsError:
        log.error("another run is active (lock file %s). If it crashed, delete the file and run again.", lock)
        return 2

    conn = None
    try:
        log.info("run started, run_date=%s, workdir=%s", run_date, workdir)
        conn = sqlite3.connect(dirs["data"] / "rpa.db", timeout=10)
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
        started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with conn:
            conn.execute("INSERT INTO runs (run_id, run_date, started_at) VALUES (?,?,?)", (run_id, run_date, started))

        stats = process_inbox(conn, dirs["inbox"], dirs["archive"], dirs["quarantine"], run_id, run_date, wait, log)

        data = report.fetch(conn, run_date)
        xlsx = report.build(data, run_date, dirs["reports"] / f"reconciliation_{run_date}.xlsx")
        log.info("report written: %s", xlsx)

        counts = {}
        for row in data["invoices"]:
            counts[row[6]] = counts.get(row[6], 0) + 1
        warnings = stats["rows_rejected"] > 0 or stats["files_quarantined"] > 0
        status = "warnings" if warnings else "success"
        summary = {"run_id": run_id, "run_date": run_date, "status": status, **stats,
                   "invoice_status": counts, "orphan_payments": len(data["orphans"]), "unusual_invoices": len(data["outliers"]),
                   "report": str(xlsx.name)}
        (dirs["reports"] / "run_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        with conn:
            conn.execute("UPDATE runs SET status = ?, finished_at = ? WHERE run_id = ?",
                         (status, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), run_id))
        log.info("run finished with status=%s %s", status, json.dumps(summary["invoice_status"]))
        return 1 if warnings else 0
    except Exception as e:
        log.error("run failed: %s\n%s", e, traceback.format_exc())
        if conn is not None:
            try:
                with conn:
                    conn.execute("UPDATE runs SET status = 'failed', finished_at = ? WHERE run_id = ?",
                                 (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), run_id))
            except sqlite3.Error:
                pass
        return 2
    finally:
        if conn is not None:
            conn.close()
        lock.unlink(missing_ok=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="rpa", description="Finance reconciliation robot")
    ap.add_argument("--workdir", default="workspace", help="folder with inbox/, archive/, reports/ ... (created if missing)")
    ap.add_argument("--run-date", default=None, help="YYYY-MM-DD used to decide overdue invoices (default: today)")
    ap.add_argument("--retry-wait", type=float, default=0.5, help="seconds between retries for locked files")
    args = ap.parse_args(argv)
    try:
        run_date = date.fromisoformat(args.run_date).isoformat() if args.run_date else date.today().isoformat()
    except ValueError:
        print("error: --run-date must be YYYY-MM-DD", file=sys.stderr)
        return 2
    return run(Path(args.workdir), run_date, args.retry_wait)
