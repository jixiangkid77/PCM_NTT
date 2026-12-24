"""Start of a run and tables that go to the log and to a CSV file."""
from . import runs


def start(exp, title):
    """New run directory and logger."""
    run_dir, stamp = runs.new_run(exp)
    log = runs.get_logger(exp, stamp)
    log.info(f"{exp} run {stamp}: {title}")
    return run_dir, log


def table(run_dir, name, rows, log):
    """Write rows (dictionaries with the same keys) to <name>.csv and to the log."""
    runs.save_csv(run_dir / f"{name}.csv", rows)
    keys = list(rows[0])
    width = [max(len(str(k)), *(len(str(r[k])) for r in rows)) for k in keys]
    log.info(name)
    for r in [dict(zip(keys, keys))] + rows:
        log.info("  " + "  ".join(str(r[k]).rjust(w) for k, w in zip(keys, width)))


def finish(run_dir, log, config, script):
    """Record the parameters and the hashes of the code."""
    files = [script] + sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, config, files)
    log.info("done")


def latest(exp):
    """Directory of the last formal run of an experiment."""
    d = sorted(p for p in (runs.ROOT / "results" / exp).iterdir() if not p.name.endswith("_smoke"))
    return d[-1]
