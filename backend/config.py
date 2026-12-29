"""Central configuration for the Education Fee Query Assistant backend.

All secrets and environment-specific settings come from environment variables
(loaded from backend/.env by python-dotenv). Nothing sensitive is hardcoded.
"""
from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load backend/.env (and an optional project-root .env) without overriding
# variables that were already exported in the real environment.
load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Base configuration used by the Flask app factory."""

    # --- Flask core -------------------------------------------------------
    SECRET_KEY = os.getenv("SECRET_KEY", "")
    DEBUG = _as_bool(os.getenv("DEBUG"), False)
    TESTING = False
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024
    JSON_SORT_KEYS = False
    PROPAGATE_EXCEPTIONS = False

    # --- JWT --------------------------------------------------------------
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
    JWT_ALGORITHM = "HS256"
    JWT_EXPIRES_HOURS = int(os.getenv("JWT_EXPIRES_HOURS", "12"))

    # --- Database ---------------------------------------------------------
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "")
    SQLALCHEMY_TEST_DATABASE_URI = os.getenv("TEST_DATABASE_URL", "")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 1800}

    PG_LOCAL_CLUSTER = _as_bool(os.getenv("PG_LOCAL_CLUSTER"), False)
    PG_BIN_DIR = os.getenv("PG_BIN_DIR", "")
    PG_DATA_DIR = os.getenv("PG_DATA_DIR", "")
    PG_PORT = int(os.getenv("PG_PORT", "5433"))

    # --- Web --------------------------------------------------------------
    CORS_ORIGINS = _split_csv(os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"))
    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = int(os.getenv("PORT", "5000"))

    # --- Paths ------------------------------------------------------------
    PROJECT_ROOT = PROJECT_ROOT
    UPLOAD_DIR = PROJECT_ROOT / "data" / "documents" / "uploads"
    DATA_DIR = PROJECT_ROOT / "data"
    PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
    EVALUATION_DIR = PROJECT_ROOT / "data" / "evaluation"
    SAMPLE_QUERY_DIR = PROJECT_ROOT / "data" / "sample_queries"
    VECTOR_DIR = PROJECT_ROOT / "vector_db" / "faiss_index"
    VECTOR_META_DIR = PROJECT_ROOT / "vector_db" / "metadata"
    DATABASE_DIR = PROJECT_ROOT / "database"

    # --- AI / RAG ---------------------------------------------------------
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
    EMBEDDING_FALLBACK_MODEL = os.getenv(
        "EMBEDDING_FALLBACK_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    )
    EMBEDDING_DEVICE = os.getenv("EMBEDDING_DEVICE", "cpu")
    RAG_TOP_K = int(os.getenv("RAG_TOP_K", "5"))
    RAG_MIN_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.35"))
    # Above this cosine similarity a retrieved passage is accepted on semantic
    # score alone; below it, a lexical-overlap guard must confirm relevance.
    RAG_STRONG_SCORE = float(os.getenv("RAG_STRONG_SCORE", "0.58"))

    # --- Feature flags ----------------------------------------------------
    ALLOW_DEMO_SEED = _as_bool(os.getenv("ALLOW_DEMO_SEED"), False)
    RATE_LIMIT_ENABLED = _as_bool(os.getenv("RATE_LIMIT_ENABLED"), True)
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "25"))

    @classmethod
    def validate(cls) -> None:
        """Fail fast on missing critical configuration."""
        missing = []
        if not cls.SECRET_KEY:
            missing.append("SECRET_KEY")
        if not cls.JWT_SECRET_KEY:
            missing.append("JWT_SECRET_KEY")
        if not cls.SQLALCHEMY_DATABASE_URI:
            missing.append("DATABASE_URL")
        if missing:
            raise RuntimeError(
                "Missing required environment variables: " + ", ".join(missing)
                + ". Copy backend/.env.example to backend/.env and set them."
            )


class TestingConfig(Config):
    TESTING = True
    DEBUG = False
    RATE_LIMIT_ENABLED = False
    ALLOW_DEMO_SEED = True
    SQLALCHEMY_DATABASE_URI = Config.SQLALCHEMY_TEST_DATABASE_URI or Config.SQLALCHEMY_DATABASE_URI
    JWT_SECRET_KEY = Config.JWT_SECRET_KEY or "testing-only-jwt-secret-not-for-production"
    SECRET_KEY = Config.SECRET_KEY or "testing-only-secret"


def get_config(name: str | None = None) -> type[Config]:
    if name == "testing" or os.getenv("FLASK_ENV") == "testing":
        return TestingConfig
    return Config


def ensure_directories() -> None:
    for folder in (
        Config.UPLOAD_DIR, Config.PROCESSED_DIR, Config.EVALUATION_DIR,
        Config.SAMPLE_QUERY_DIR, Config.VECTOR_DIR, Config.VECTOR_META_DIR,
    ):
        Path(folder).mkdir(parents=True, exist_ok=True)


def to_psycopg_dsn(sqlalchemy_url: str) -> str:
    """Convert 'postgresql+psycopg://...' into a libpq DSN for psycopg."""
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://", 1)
