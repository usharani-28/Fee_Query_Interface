"""Create an administrator account securely (there is no public admin registration).

    python scripts/create_admin.py --email admin@college.edu --name "Fee Admin" --prompt-password

Without --prompt-password a strong random password is generated and shown once.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import run  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(run.main(["create-admin", *sys.argv[1:]]))
