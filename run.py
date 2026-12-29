#!/usr/bin/env python
"""Command-line entry point for the Education Fee Query Assistant.

Run from the project root with the project virtual environment:

    python run.py serve                 # start the Flask API (default command)
    python run.py init-db               # create tables from database/schema.sql
    python run.py create-admin --email admin@college.edu --name "Fee Admin"
    python run.py seed-demo             # fictional demo data (+ sample PDFs + FAISS)
    python run.py generate-samples      # regenerate fictional sample PDFs/questions
    python run.py ingest-samples        # ingest sample PDFs through the RAG pipeline
    python run.py rebuild-index         # rebuild the FAISS index from PostgreSQL chunks
    python run.py evaluate              # run the evaluation harness and write metrics
    python run.py start-db | stop-db | db-status   # project-local PostgreSQL (port 5433)
    python run.py warmup                # preload the embedding model

All configuration is read from environment variables / backend/.env.
No credentials are hardcoded anywhere.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

from backend.config import Config, ensure_directories  # noqa: E402


# ---------------------------------------------------------------------------
# PostgreSQL local cluster helpers (project-local cluster on port 5433)
# ---------------------------------------------------------------------------
def _pg_exe(name: str) -> str:
    base = Path(Config.PG_BIN_DIR) if Config.PG_BIN_DIR else None
    if base:
        candidate = base / (name + (".exe" if os.name == "nt" else ""))
        if candidate.exists():
            return str(candidate)
    found = shutil.which(name)
    if found:
        return found
    raise RuntimeError(
        f"PostgreSQL binary '{name}' was not found. Set PG_BIN_DIR in backend/.env "
        "(for example C:\\Program Files\\PostgreSQL\\17\\bin)."
    )


def _pg_port() -> int:
    return int(Config.PG_PORT or 5433)


def _pg_ready() -> bool:
    try:
        exe = _pg_exe("pg_isready")
    except RuntimeError:
        return False
    result = subprocess.run([exe, "-h", "localhost", "-p", str(_pg_port())], capture_output=True, text=True, timeout=15)
    return result.returncode == 0


def _local_cluster_args() -> tuple[str, str]:
    if not Config.PG_LOCAL_CLUSTER:
        raise RuntimeError("PG_LOCAL_CLUSTER is not enabled. Set PG_LOCAL_CLUSTER=true to manage the project-local cluster.")
    if not Config.PG_DATA_DIR:
        raise RuntimeError("PG_DATA_DIR is not set in backend/.env.")
    data_dir = Path(Config.PG_DATA_DIR)
    if not (data_dir / "PG_VERSION").exists():
        raise RuntimeError(f"No PostgreSQL data directory found at {data_dir}.")
    log_file = data_dir.parent / "pgdata.log"
    return str(data_dir), str(log_file)


def cmd_db_status(_args) -> int:
    port = _pg_port()
    ready = _pg_ready()
    print(f"PostgreSQL on localhost:{port}: {'RUNNING (accepting connections)' if ready else 'NOT RUNNING'}")
    if Config.PG_LOCAL_CLUSTER and Config.PG_DATA_DIR:
        print(f"Project-local data directory: {Config.PG_DATA_DIR}")
    return 0 if ready else 1


def cmd_start_db(_args) -> int:
    if _pg_ready():
        print(f"PostgreSQL is already running on localhost:{_pg_port()}.")
        return 0
    data_dir, log_file = _local_cluster_args()
    pg_ctl = _pg_exe("pg_ctl")
    command = [pg_ctl, "start", "-D", data_dir, "-l", log_file, "-o", f"-p {_pg_port()}", "-w", "-t", "60"]
    print("Starting project-local PostgreSQL cluster ...")
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode == 0:
        print(f"PostgreSQL started on localhost:{_pg_port()}.")
        print((result.stdout or "").strip())
        return 0
    print("Failed to start PostgreSQL:")
    print((result.stderr or result.stdout or "").strip())
    if Path(log_file).exists():
        print("---- last lines of server log ----")
        print("\n".join(Path(log_file).read_text(encoding="utf-8", errors="replace").splitlines()[-15:]))
    return 1


def cmd_stop_db(_args) -> int:
    data_dir, _log_file = _local_cluster_args()
    pg_ctl = _pg_exe("pg_ctl")
    print("Stopping project-local PostgreSQL cluster ...")
    result = subprocess.run([pg_ctl, "stop", "-D", data_dir, "-m", "fast", "-w", "-t", "60"],
                            capture_output=True, text=True, timeout=120)
    print((result.stdout or result.stderr or "").strip())
    return 0 if result.returncode == 0 else 1


# ---------------------------------------------------------------------------
# Web server
# ---------------------------------------------------------------------------
def cmd_serve(args) -> int:
    from backend.app import create_app

    app = create_app()
    host = args.host or app.config.get("HOST", "127.0.0.1")
    port = int(args.port or app.config.get("PORT", 5000))
    print("=" * 72)
    print(" Education Fee Query Assistant - Flask API")
    print(f" API base   : http://{host}:{port}/api")
    print(f" Health     : http://{host}:{port}/api/health")
    print(f" CORS allow : {', '.join(app.config.get('CORS_ORIGINS') or [])}")
    print(f" Gemini LLM : {'configured' if app.config.get('GEMINI_API_KEY') else 'not configured -> grounded extractive fallback'}")
    print(" Frontend   : cd frontend && npm run dev   (Vite proxies /api to this server)")
    print("=" * 72)
    app.run(host=host, port=port, debug=bool(args.debug), use_reloader=bool(args.reload), threaded=True)
    return 0


# ---------------------------------------------------------------------------
# Database commands
# ---------------------------------------------------------------------------
def _friendly_db_error(exc: Exception) -> None:
    print("Database connection failed:")
    print(f"  {type(exc).__name__}: {str(exc)[:300]}")
    if Config.PG_LOCAL_CLUSTER:
        print(f"Hint: make sure the project-local PostgreSQL cluster is running on port {_pg_port()} "
              "(`python run.py start-db` then `python run.py db-status`).")
    print("Hint: verify DATABASE_URL in backend/.env.")


def cmd_init_db(_args) -> int:
    from backend.app import create_app
    from backend.database.db_connection import init_database_schema, raw_connection

    app = create_app()
    try:
        init_database_schema(app)
        with app.app_context():
            with raw_connection(app) as conn:
                tables = [r[0] for r in conn.execute(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
                ).fetchall()]
        print(f"Schema ensured from database/schema.sql. Tables present ({len(tables)}):")
        print(", ".join(tables))
        return 0
    except Exception as exc:  # noqa: BLE001
        _friendly_db_error(exc)
        return 1


def cmd_create_admin(args) -> int:
    from backend.app import create_app
    from backend.database.db_connection import db
    from backend.database.models import AdminProfile, User
    from backend.services.auth_service import ensure_roles
    from backend.utils.errors import ApiError
    from backend.utils.security import generate_password, hash_password
    from backend.utils.validators import clean_string, validate_email, validate_password

    email = (args.email or "").strip()
    if not email:
        if not sys.stdin.isatty():
            print("Error: --email is required in non-interactive mode.")
            return 2
        email = input("Administrator email: ").strip()
    full_name = (args.name or "").strip()
    if not full_name:
        if not sys.stdin.isatty():
            print("Error: --name is required in non-interactive mode.")
            return 2
        full_name = input("Administrator full name: ").strip()

    generated_password: str | None = None
    if args.prompt_password:
        pw1 = getpass.getpass("New admin password (min 8 chars, letter + digit): ")
        pw2 = getpass.getpass("Confirm password: ")
        if pw1 != pw2:
            print("Error: passwords do not match.")
            return 2
        password = pw1
    elif args.password:
        password = args.password
    else:
        generated_password = generate_password()
        password = generated_password

    app = create_app()
    with app.app_context():
        try:
            email = validate_email(email)
            full_name = clean_string(full_name, "full_name", min_len=2, max_len=150)
            password = validate_password(password)
            if db.session.query(User.id).filter(User.email == email).first():
                print(f"Error: an account with email {email} already exists.")
                return 1
            roles = ensure_roles()
            user = User(email=email, password_hash=hash_password(password), role_id=roles["admin"].id,
                        full_name=full_name, is_active=True)
            db.session.add(user)
            db.session.flush()
            designation = clean_string(args.designation or "Fee Administrator", "designation", max_len=100)
            db.session.add(AdminProfile(user_id=user.id, designation=designation))
            db.session.commit()
        except ApiError as exc:
            db.session.rollback()
            print(f"Error: {exc.message}")
            return 1
        except Exception as exc:  # noqa: BLE001
            db.session.rollback()
            _friendly_db_error(exc)
            return 1

    print("Administrator account created.")
    print(f"  Email      : {email}")
    print(f"  Full name  : {full_name}")
    print(f"  Designation: {designation}")
    if generated_password:
        print(f"  Password   : {generated_password}")
        print("  (Generated password shown once. Store it securely; it is hashed in the database.)")
    else:
        print("  Password   : (as supplied - not displayed)")
    return 0


def cmd_seed_demo(args) -> int:
    from backend.app import create_app
    from backend.services.seeder import SeederError, seed_demo

    credentials_path = None
    if not args.no_credentials_file:
        credentials_path = Path(args.credentials_file) if args.credentials_file else PROJECT_ROOT / "DEMO_CREDENTIALS.md"

    if not args.no_documents:
        print("Note: document ingestion loads BAAI/bge-m3 on CPU. The first load can take about a minute.")
    app = create_app()
    try:
        with app.app_context():
            credentials = seed_demo(
                password=args.password or None,
                reset=bool(args.reset),
                ingest_documents=not args.no_documents,
                dump_sql=not args.no_snapshot,
                credentials_path=credentials_path,
            )
    except SeederError as exc:
        print(f"Error: {exc}")
        return 1
    except Exception as exc:  # noqa: BLE001
        _friendly_db_error(exc)
        return 1

    counts = credentials["counts"]
    print("Fictional demo data seeded successfully.")
    print(f"  Accounts : 1 admin, {counts['students_registered']} students, {counts['parents']} parents")
    print(f"  Fees     : {counts['fee_categories']} categories, {counts['fee_structures']} structures, "
          f"{counts['payments']} verified payments, {counts['receipts']} receipts")
    if credentials["sample_documents"]:
        processed = sum(1 for r in credentials["sample_documents"] if r.get("status") == "processed")
        print(f"  Documents: {processed}/{len(credentials['sample_documents'])} sample PDFs processed and indexed")
    if credentials.get("credentials_file"):
        print(f"  Credentials written to: {credentials['credentials_file']} (gitignored, local only)")
    else:
        print("  No credentials file written (--no-credentials-file).")
    if credentials.get("sql_snapshot"):
        print(f"  SQL snapshot written to: {credentials['sql_snapshot']}")
    if args.print_credentials:
        print(json.dumps(credentials, indent=2, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------------
# RAG / sample data commands
# ---------------------------------------------------------------------------
def cmd_generate_samples(_args) -> int:
    from backend.scripts.generate_sample_data import generate_all

    result = generate_all()
    print(f"Generated {len(result['documents'])} fictional sample PDFs in data/documents/samples/")
    print(f"Generated {result['query_count']} sample queries in {result['queries_file']}")
    return 0


def cmd_ingest_samples(_args) -> int:
    from backend.app import create_app
    from backend.database.models import Role, User
    from backend.scripts.generate_sample_data import generate_sample_documents
    from backend.services.document_service import ingest_sample_documents

    generate_sample_documents()
    app = create_app()
    with app.app_context():
        admin = (
            User.query.join(Role, User.role_id == Role.id).filter(Role.name == "admin").order_by(User.id).first()
        )
        if admin is None:
            print("No administrator account exists yet. Create one first: python run.py create-admin ...")
            return 1
        print("Ingesting sample PDFs (loading BAAI/bge-m3 may take about a minute on first use) ...")
        results = ingest_sample_documents(admin_user=admin, process=True)
    for r in results:
        detail = r.get("error") or f"chunks={r.get('chunks', r.get('doc_status', '-'))}"
        print(f"  [{r['status']:14}] {r['filename']}  {detail}")
    return 0 if all(r["status"] != "failed" for r in results) else 1


def cmd_rebuild_index(_args) -> int:
    from backend.app import create_app
    from backend.services.document_service import rebuild_index

    app = create_app()
    with app.app_context():
        print("Rebuilding FAISS index from processed document chunks in PostgreSQL ...")
        result = rebuild_index()
    print(json.dumps(result, indent=2))
    return 0


def cmd_warmup(_args) -> int:
    from backend.app import create_app
    from rag_pipeline.embedding_generator import get_embedding_generator
    from rag_pipeline.llm_generator import get_llm_generator

    app = create_app()
    with app.app_context():
        generator = get_embedding_generator()
        print("Loading embedding model (first load can take about a minute on CPU) ...")
        generator.load()
        print(json.dumps({"embedding": generator.model_info(), "llm": get_llm_generator().status()}, indent=2))
    return 0


def cmd_evaluate(args) -> int:
    from backend.app import create_app
    from backend.scripts.evaluate_system import run_evaluation

    app = create_app()
    with app.app_context():
        report = run_evaluation(output_dir=args.output, use_llm=args.use_llm, quick=args.quick)
    print("Evaluation complete.")
    print(f"  Report     : {report['artifacts']['report_json']}")
    print(f"  Summary MD : {report['artifacts']['report_md']}")
    for name, value in report.get("headline", {}).items():
        print(f"  {name}: {value}")
    return 0


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run.py",
        description="Education Fee Query Assistant - backend CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python run.py serve\n"
            "  python run.py init-db\n"
            "  python run.py create-admin --email admin@example.edu --name \"Fee Admin\"\n"
            "  python run.py seed-demo --reset\n"
            "  python run.py start-db\n"
        ),
    )
    sub = parser.add_subparsers(dest="command")

    p_serve = sub.add_parser("serve", help="Start the Flask API server")
    p_serve.add_argument("--host", default=None, help="Bind host (default from HOST, 127.0.0.1)")
    p_serve.add_argument("--port", type=int, default=None, help="Port (default from PORT, 5000)")
    p_serve.add_argument("--debug", action="store_true", help="Enable Flask debug mode")
    p_serve.add_argument("--reload", action="store_true", help="Enable the Werkzeug auto-reloader")
    p_serve.set_defaults(func=cmd_serve)

    p_init = sub.add_parser("init-db", help="Create tables from database/schema.sql")
    p_init.set_defaults(func=cmd_init_db)

    p_admin = sub.add_parser("create-admin", help="Create an administrator account (never publicly registerable)")
    p_admin.add_argument("--email", default=None)
    p_admin.add_argument("--name", default=None, help="Administrator full name")
    p_admin.add_argument("--designation", default="Fee Administrator")
    p_admin.add_argument("--password", default=None, help="Use a supplied password instead of generating one")
    p_admin.add_argument("--prompt-password", action="store_true", help="Prompt securely for the password")
    p_admin.set_defaults(func=cmd_create_admin)

    p_seed = sub.add_parser("seed-demo", help="Seed fictional demonstration data (demo accounts, fees, payments, documents)")
    p_seed.add_argument("--reset", action="store_true", help="DESTRUCTIVE: drop and recreate the schema before seeding")
    p_seed.add_argument("--password", default=None, help="Shared password for demo accounts (default: generated)")
    p_seed.add_argument("--no-documents", action="store_true", help="Skip generating/ingesting sample PDFs into FAISS")
    p_seed.add_argument("--no-snapshot", action="store_true", help="Skip writing database/seed_data.sql")
    p_seed.add_argument("--credentials-file", default=None, help="Path for demo credentials file (default DEMO_CREDENTIALS.md)")
    p_seed.add_argument("--no-credentials-file", action="store_true", help="Do not write a credentials file")
    p_seed.add_argument("--print-credentials", action="store_true", help="Print credentials JSON to the console")
    p_seed.set_defaults(func=cmd_seed_demo)

    p_samples = sub.add_parser("generate-samples", help="Generate fictional sample PDFs and multilingual sample questions")
    p_samples.set_defaults(func=cmd_generate_samples)

    p_ingest = sub.add_parser("ingest-samples", help="Upload and index sample PDFs through the RAG pipeline")
    p_ingest.set_defaults(func=cmd_ingest_samples)

    p_rebuild = sub.add_parser("rebuild-index", help="Rebuild the FAISS index from processed document chunks")
    p_rebuild.set_defaults(func=cmd_rebuild_index)

    p_warm = sub.add_parser("warmup", help="Preload the embedding model and report model configuration")
    p_warm.set_defaults(func=cmd_warmup)

    p_eval = sub.add_parser("evaluate", help="Run the evaluation harness and generate metrics/charts")
    p_eval.add_argument("--output", default=None, help="Output directory (default data/evaluation/results)")
    p_eval.add_argument("--use-llm", action="store_true", help="Also evaluate Gemini if GEMINI_API_KEY is configured")
    p_eval.add_argument("--quick", action="store_true", help="Run a smaller evaluation subset")
    p_eval.set_defaults(func=cmd_evaluate)

    for name, func, help_text in (
        ("start-db", cmd_start_db, "Start the project-local PostgreSQL cluster (port 5433)"),
        ("stop-db", cmd_stop_db, "Stop the project-local PostgreSQL cluster"),
        ("db-status", cmd_db_status, "Check whether PostgreSQL is accepting connections"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(func=func)

    return parser


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    known = {"serve", "init-db", "create-admin", "seed-demo", "generate-samples", "ingest-samples",
             "rebuild-index", "warmup", "evaluate", "start-db", "stop-db", "db-status"}
    if not raw:
        raw = ["serve"]
    elif raw[0].startswith("-") and raw[0] not in ("-h", "--help") and raw[0] not in known:
        raw = ["serve"] + raw
    parser = build_parser()
    args = parser.parse_args(raw)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    ensure_directories()
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
