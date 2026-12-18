"""Runtime configuration, read once from environment variables (and an optional .env file)."""

from __future__ import annotations

import logging
import os
import secrets
from pathlib import Path

try:  # python-dotenv is optional: plain environment variables always work.
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

BACKEND_DIR = Path(__file__).resolve().parents[1]
if load_dotenv is not None:
    load_dotenv(BACKEND_DIR / ".env")

logger = logging.getLogger("access_control")

_TRUE = {"1", "true", "yes", "on"}
# Placeholder values shipped in examples must never be used as a real signing key.
_PLACEHOLDER_SECRETS = {"", "replace-with-a-long-random-secret", "change-me-before-production"}


def _csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


DATASET_DIR = Path(os.getenv("DATASET_DIR") or BACKEND_DIR / "sample_data")
DATA_DIR = BACKEND_DIR / "data"
DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{DATA_DIR / 'local.db'}"

JWT_ALGORITHM = "HS256"
TOKEN_TTL_MINUTES = int(os.getenv("TOKEN_TTL_MINUTES", "120"))
JWT_SECRET = os.getenv("JWT_SECRET", "").strip()
if JWT_SECRET in _PLACEHOLDER_SECRETS:
    JWT_SECRET = secrets.token_urlsafe(48)
    logger.warning(
        "JWT_SECRET is not set: using a random per-process key. Tokens stop working after a restart; "
        "set JWT_SECRET to a long random value outside local development."
    )

CORS_ORIGINS = _csv(os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"))
# The demo login issues a token for any listed user without a password. Turn it off outside demos.
DEMO_LOGIN_ENABLED = os.getenv("DEMO_LOGIN_ENABLED", "true").strip().lower() in _TRUE
if DEMO_LOGIN_ENABLED:
    logger.warning(
        "DEMO_LOGIN_ENABLED is on: anyone who can reach the API can sign in as any user without a "
        "password. Set DEMO_LOGIN_ENABLED=false and give users a password_hash outside local demos."
    )

# When false, users who are not tenant_admin only see how many documents were blocked, not which.
# The audit log always records the blocked document ids.
SHOW_DENIED_DOCUMENTS = os.getenv("SHOW_DENIED_DOCUMENTS", "true").strip().lower() in _TRUE

# Page chunks written by scripts/ingest_pdfs.py. Used instead of the .md text when the file exists.
CHUNKS_PATH = Path(os.getenv("CHUNKS_PATH") or DATA_DIR / "chunks.jsonl")

def _int(name: str, default: int) -> int:
    value = os.getenv(name, "").strip()
    try:
        return int(value) if value else default
    except ValueError:
        logger.warning("%s=%r is not a whole number; using %d", name, value, default)
        return default


# Requests per minute; 0 turns the limit off. Counted in memory, per API process.
ASK_RATE_LIMIT_PER_MINUTE = _int("ASK_RATE_LIMIT_PER_MINUTE", 30)
LOGIN_RATE_LIMIT_PER_MINUTE = _int("LOGIN_RATE_LIMIT_PER_MINUTE", 10)

# Audit rows older than this many days are deleted; 0 keeps them forever.
AUDIT_RETENTION_DAYS = _int("AUDIT_RETENTION_DAYS", 90)
# When false, the audit log stores a placeholder instead of the question text.
AUDIT_STORE_QUESTIONS = os.getenv("AUDIT_STORE_QUESTIONS", "true").strip().lower() in _TRUE

# How often (seconds) the API checks whether users.json, the manifest, the documents or the chunks
# file changed on disk, and reloads them. 0 checks on every request.
CATALOG_CHECK_SECONDS = _int("CATALOG_CHECK_SECONDS", 2)

MAX_QUESTION_LENGTH = 2000
CANDIDATE_LIMIT = 6
ANSWER_SOURCE_LIMIT = 2
AUDIT_LIMIT_MAX = 100

if DATABASE_URL.startswith("sqlite"):
    DATA_DIR.mkdir(exist_ok=True)
