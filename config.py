import os
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


class Config:
    APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
    IS_PRODUCTION = APP_ENV == "production"

    SECRET_KEY = os.getenv("SECRET_KEY")
    if not SECRET_KEY:
        if IS_PRODUCTION:
            raise RuntimeError("SECRET_KEY must be configured for production.")
        SECRET_KEY = "fitpluse-local-development-only"

    MONGO_URI = os.getenv("MONGO_URI")
    if not MONGO_URI:
        if IS_PRODUCTION:
            raise RuntimeError("MONGO_URI must be configured for production.")
        MONGO_URI = "mongodb://localhost:27017/"

    MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "fitpulse")
    MEMBERSHIP_PAYMENT_MODE = os.getenv(
        "MEMBERSHIP_PAYMENT_MODE",
        "razorpay" if IS_PRODUCTION else "demo",
    ).strip().lower()
    if MEMBERSHIP_PAYMENT_MODE not in {"demo", "razorpay"}:
        raise RuntimeError("MEMBERSHIP_PAYMENT_MODE must be 'demo' or 'razorpay'.")
    if IS_PRODUCTION and MEMBERSHIP_PAYMENT_MODE == "demo":
        raise RuntimeError("Demo membership payments cannot be enabled in production.")

    RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID")
    RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET")
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")
    ADMIN_NAME = os.getenv("ADMIN_NAME", "Site Admin").strip()
    TRUSTED_HOSTS = [
        host.strip()
        for host in os.getenv("TRUSTED_HOSTS", "").split(",")
        if host.strip()
    ] or None

    if IS_PRODUCTION and not TRUSTED_HOSTS:
        raise RuntimeError("TRUSTED_HOSTS must contain your production domain.")

    DEBUG = (
        False
        if IS_PRODUCTION
        else os.getenv("FLASK_DEBUG", "False").lower() in {"1", "true", "yes"}
    )
    SESSION_COOKIE_SECURE = IS_PRODUCTION
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
