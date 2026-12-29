"""One-step database setup: start the local PostgreSQL cluster (if configured),
create the schema, and optionally load fictional demo data.

    python scripts/setup_database.py            # start DB + create tables (safe, idempotent)
    python scripts/setup_database.py --demo     # ... and seed fictional demo data (only into an EMPTY database)

It never drops a database. Re-seeding an existing database requires the explicit
`python run.py seed-demo --reset` command.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import run  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="seed fictional demo data into an empty database")
    args = parser.parse_args()
    from backend.config import Config

    if Config.PG_LOCAL_CLUSTER and run.main(["start-db"]) != 0:
        return 1
    if run.main(["db-status"]) != 0:
        print("PostgreSQL is not reachable. Check DATABASE_URL in backend/.env.")
        return 1
    if run.main(["init-db"]) != 0:
        return 1
    if args.demo:
        return run.main(["seed-demo"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
