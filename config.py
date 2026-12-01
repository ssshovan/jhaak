"""
App settings. Values come from the .env file (never committed to GitHub).

Local:      DATABASE_URL=mysql+pymysql://root:@localhost/jhaak_db   (XAMPP)
Production: DATABASE_URL points to TiDB Cloud (set on Render).
"""
import os

from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")

    # Database
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", "mysql+pymysql://root:@localhost/jhaak_db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # pre_ping + recycle: avoid "MySQL server has gone away" on idle connections
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}

    # Uploads (product images)
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024  # 8 MB per request
