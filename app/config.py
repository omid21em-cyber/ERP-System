import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


class Config:
    APP_NAME = os.getenv("APP_NAME", "ERP Solar & Project Management")
    APP_VERSION = "1.0.0-final"
    ENV_NAME = os.getenv("FLASK_ENV", os.getenv("APP_ENV", "development"))

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-erp-2026")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "postgresql://postgres:postgres@localhost:5432/erp_db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }

    # Security & Session Defaults (Baseline Version 1)
    MAX_FAILED_LOGIN_ATTEMPTS = int(os.getenv("MAX_FAILED_LOGIN_ATTEMPTS", "5"))
    ACCOUNT_LOCK_MINUTES = int(os.getenv("ACCOUNT_LOCK_MINUTES", "15"))
    CAPTCHA_THRESHOLD = int(os.getenv("CAPTCHA_THRESHOLD", "3"))
    SESSION_IDLE_TIMEOUT_MINUTES = int(os.getenv("SESSION_IDLE_TIMEOUT_MINUTES", "15"))
    SESSION_MAX_DURATION_MINUTES = int(os.getenv("SESSION_MAX_DURATION_MINUTES", "60"))
    SESSION_EXTENSION_MINUTES = int(os.getenv("SESSION_EXTENSION_MINUTES", "10"))
    PERMANENT_SESSION_LIFETIME = timedelta(hours=int(os.getenv("PERMANENT_SESSION_HOURS", "2")))

    # Cookie & Proxy Hardening (enabled cleanly in production or via env)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() in ("1", "true", "yes")
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SECURE = os.getenv("REMEMBER_COOKIE_SECURE", "false").lower() in ("1", "true", "yes")
    PREFERRED_URL_SCHEME = os.getenv("PREFERRED_URL_SCHEME", "http")

    # Upload & Storage settings
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH_MB", "25")) * 1024 * 1024
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", os.path.join(BASE_DIR, "storage"))
    BACKUP_FOLDER = os.getenv("BACKUP_FOLDER", os.path.join(BASE_DIR, "backups"))
    LOG_FOLDER = os.getenv("LOG_FOLDER", os.path.join(BASE_DIR, "logs"))


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "true").lower() in ("1", "true", "yes")
    REMEMBER_COOKIE_SECURE = os.getenv("REMEMBER_COOKIE_SECURE", "true").lower() in ("1", "true", "yes")
    PREFERRED_URL_SCHEME = os.getenv("PREFERRED_URL_SCHEME", "https")


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "dev": DevelopmentConfig,
    "production": ProductionConfig,
    "prod": ProductionConfig,
    "default": Config,
}
