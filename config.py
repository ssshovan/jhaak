
import os

import certifi
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")

    # Database
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://root:@localhost/jhaak_db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280
    }
    # Online database (TiDB Cloud) only accepts encrypted connections
    if "tidbcloud.com" in SQLALCHEMY_DATABASE_URI:
        SQLALCHEMY_ENGINE_OPTIONS["connect_args"] = {
            "ssl_ca": certifi.where(),
            "ssl_verify_cert": True,
            "ssl_verify_identity": True,
        }

    # Uploads
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024
    # Set only on the hosted site: product images then go to Cloudinary
    CLOUDINARY_URL = os.getenv("CLOUDINARY_URL")

    # SSLCommerz Sandbox (Existing Configuration)
    SSLCZ_STORE_ID = os.getenv("SSLCZ_STORE_ID")
    SSLCZ_STORE_PASSWD = os.getenv("SSLCZ_STORE_PASSWD")

    SSLCZ_IS_SANDBOX = (
        os.getenv("SSLCZ_IS_SANDBOX", "True")
        .strip()
        .lower() in {"1", "true", "yes", "on"}
    )

    # Stripe Checkout (Test Mode)
    STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY")
    STRIPE_PUBLISHABLE_KEY = os.getenv("STRIPE_PUBLISHABLE_KEY")
    STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET")

    # Telegram Deal Alerts (Module 3)
    TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
    TELEGRAM_BOT_USERNAME = os.getenv(
        "TELEGRAM_BOT_USERNAME",
        "JhaakDealsBot"
    )

    # Gemini AI (Module 3)
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    GEMINI_MODEL = os.getenv(
        "GEMINI_MODEL",
        "gemini-3.5-flash-lite"
    )
    # Brevo Transactional Email (Module 3)
    BREVO_API_KEY = os.getenv("BREVO_API_KEY")
    BREVO_SENDER_EMAIL = os.getenv("BREVO_SENDER_EMAIL")
    BREVO_SENDER_NAME = os.getenv("BREVO_SENDER_NAME", "Jhaak")