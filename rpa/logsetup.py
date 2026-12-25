import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup(log_dir: Path, run_id: str) -> logging.Logger:
    """Console + rotating file log. Every line carries the run id so one run can be found with grep."""
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("rpa")
    logger.setLevel(logging.INFO)
    for h in list(logger.handlers):  # avoid duplicate lines when called twice (tests)
        logger.removeHandler(h)
        h.close()
    fmt = logging.Formatter(f"%(asctime)s %(levelname)-7s [{run_id}] %(message)s")
    file_handler = RotatingFileHandler(log_dir / "rpa.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    file_handler.setFormatter(fmt)
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    logger.addHandler(file_handler)
    logger.addHandler(console)
    logger.propagate = False
    return logger
