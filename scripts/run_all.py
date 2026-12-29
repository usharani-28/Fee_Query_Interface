"""Start everything for a local demo: PostgreSQL (project-local cluster), the Flask API
on http://127.0.0.1:5000 and the Vite dev server on http://localhost:5173.

    python scripts/run_all.py

Press Ctrl+C to stop the API and the frontend (the database keeps running;
stop it with `python run.py stop-db`).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import run  # noqa: E402


def main() -> int:
    from backend.config import Config

    if Config.PG_LOCAL_CLUSTER and run.main(["start-db"]) != 0:
        return 1
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        print("npm was not found. Install Node.js 20+ and run `npm install` in frontend/.")
        return 1
    if not (ROOT / "frontend" / "node_modules").exists():
        print("Installing frontend dependencies (first run) ...")
        subprocess.run([npm, "install"], cwd=ROOT / "frontend", check=True)

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    api = subprocess.Popen([sys.executable, str(ROOT / "run.py"), "serve"], cwd=ROOT, env=env)
    web = subprocess.Popen([npm, "run", "dev"], cwd=ROOT / "frontend", env=env)
    print("\nAPI      : http://127.0.0.1:5000/api/health")
    print("Frontend : http://localhost:5173   (Ctrl+C to stop)\n")
    try:
        while api.poll() is None and web.poll() is None:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for proc in (web, api):
            if proc.poll() is None:
                proc.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
