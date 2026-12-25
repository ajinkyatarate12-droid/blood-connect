import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _normalize_database_url(raw_url: str | None) -> str:
    """Return a SQLAlchemy-compatible database URL (SQLite locally, Postgres on Supabase/Render)."""
    if not raw_url:
        return f"sqlite:///{BASE_DIR / 'instance' / 'bloodconnect.db'}"
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


class Config:
    """Base application configuration using environment variables."""

    DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"
    TESTING = False

    SECRET_KEY = os.environ.get(
        "SECRET_KEY", "dev-only-bloodconnect-secret-key-change-in-production"
    )

    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.environ.get("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    _engine_options: dict = {
        "pool_pre_ping": True,
    }
    if SQLALCHEMY_DATABASE_URI.startswith("postgresql://"):
        _engine_options["pool_recycle"] = 300
        if "sslmode=" not in SQLALCHEMY_DATABASE_URI:
            _engine_options["connect_args"] = {"sslmode": "require"}
    SQLALCHEMY_ENGINE_OPTIONS = _engine_options

    # Session & Cookie Security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"

    # CSRF Protection
    WTF_CSRF_ENABLED = os.environ.get("WTF_CSRF_ENABLED", "1") == "1"
    WTF_CSRF_TIME_LIMIT = 3600

    # Login Rate Limiting (in-memory safeguard for prototype)
    LOGIN_MAX_ATTEMPTS = 5
    LOGIN_LOCKOUT_SECONDS = 300

    # Application constants
    LIFE_CREDITS_PER_DONATION = 100
    APP_NAME = "BloodConnect"
    APP_TAGLINE = "Connecting Donors, Blood Banks and Hospitals."


class TestingConfig(Config):
    """Configuration used by automated pytest suite."""

    TESTING = True
    DEBUG = False
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    SECRET_KEY = "test-secret-key-bloodconnect"
    LOGIN_MAX_ATTEMPTS = 5
    LOGIN_LOCKOUT_SECONDS = 60
