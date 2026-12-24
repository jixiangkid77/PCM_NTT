"""Run directories, logs and configuration records.

A run writes results/<id>/<run>/ and logs/<id>/<id>_<run>.log, where <run> is its
start time in JST; a run directory is never reused.
"""
import csv
import hashlib
import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JST = timezone(timedelta(hours=9), "JST")


def now():
    return datetime.now(JST)


def rel(path):
    """Path relative to the repository, with forward slashes."""
    return Path(path).resolve().relative_to(ROOT).as_posix()


def new_run(exp, suffix="", stamp=None):
    """Create or, with `stamp`, reopen the directory of a run."""
    if stamp:
        d = ROOT / "results" / exp / stamp
        assert d.is_dir(), f"no such run: {stamp}"
        return d, stamp
    stamp = now().strftime("%Y%m%d_%H%M") + suffix
    d = ROOT / "results" / exp / stamp
    d.mkdir(parents=True, exist_ok=False)
    return d, stamp


class _Formatter(logging.Formatter):
    def format(self, record):
        t = datetime.fromtimestamp(record.created, JST).strftime("%Y-%m-%d %H:%M:%S JST")
        return f"[{t}] " + record.getMessage().replace(str(ROOT) + "/", "")


def get_logger(exp, stamp):
    path = ROOT / "logs" / exp / f"{exp}_{stamp}.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger(exp)
    log.setLevel(logging.INFO)
    log.handlers.clear()
    for h in (logging.FileHandler(path, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        h.setFormatter(_Formatter())
        log.addHandler(h)
    return log


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_config(run_dir, config, files, extra=None):
    """Parameters and the hashes of the files a run was made with."""
    rec = {"config": config, "files": {rel(f): sha256(f) for f in files}}
    rec.update(extra or {})
    (run_dir / "config.json").write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")


def save_csv(path, rows):
    """Rows are dictionaries with the same keys."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
