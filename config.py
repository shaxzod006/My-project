import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

# utf-8-sig: файл читается и тогда, когда редактор Windows добавил BOM
load_dotenv(Path(__file__).parent / ".env", encoding="utf-8-sig")


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "")
    SQLALCHEMY_DATABASE_URI = "sqlite:///app.db"  # создаётся в папке instance/

    SESSION_COOKIE_HTTPONLY = True
    # Lax, а не Strict: иначе кука не вернётся при редиректе от Google
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "true").lower() != "false"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=1)

    MAX_CONTENT_LENGTH = 64 * 1024
    RATELIMIT_STORAGE_URI = "memory://"

    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    GOOGLE_REDIRECT_URI = os.getenv(
        "GOOGLE_REDIRECT_URI", "http://localhost:5000/auth/google/callback"
    ).strip()
