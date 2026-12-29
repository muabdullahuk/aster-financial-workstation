"""Create a consistent SQLite backup while the terminal is running."""

import argparse
import os
import sqlite3
from pathlib import Path
import engine


def backup(target):
    target = Path(target)
    if not (engine.ROOT / "aster.db").is_file():
        raise SystemExit("No existing database")
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    try:
        with engine.db() as source:
            dest = sqlite3.connect(target)
            try:
                source.backup(dest)
                if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Backup integrity check failed")
            finally:
                dest.close()
    except BaseException:
        target.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination")
    backup(parser.parse_args().destination)
