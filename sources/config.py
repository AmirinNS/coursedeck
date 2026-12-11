import os
from pathlib import Path

import pymongo
from dotenv import load_dotenv

load_dotenv()

# Run mode: development | testing | production
#   development — native Flask server, debug on
#   testing     — native Flask server, debug on
#   production  — waitress WSGI server, debug off
APP_ENV = os.environ.get("APP_ENV", "development").lower()
IS_PRODUCTION = APP_ENV == "production"
DEBUG = not IS_PRODUCTION

# The app and its MongoDB are assumed co-located (same host). Set MONGO_URI
# per environment in .env; testing may point at a remote/shared DB.
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "coursedeck")
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
PORT = int(os.environ.get("PORT", "5000"))
REGISTRATION_OPEN = os.environ.get("REGISTRATION_OPEN", "true").lower() == "true"
REELHOST_URL = os.environ.get("REELHOST_URL", "https://reelhost.amirinns.site")
REELHOST_API_KEY = os.environ.get("REELHOST_API_KEY")
CONTENT_ROOT = os.environ.get("CONTENT_ROOT", "content")
LITE_DIR = os.environ.get(
    "LITE_DIR", str(Path(__file__).resolve().parents[1] / "lite-dist")
)
LITE_HOST = os.environ.get("LITE_HOST")
FINAL_KEYS_DIR = os.environ.get("FINAL_KEYS_DIR") or "private/finals"

# Optional site-name override. Otherwise content/site.json supplies the brand.
SITE_NAME = os.environ.get("SITE_NAME")
SITE_URL = os.environ.get("SITE_URL", "http://localhost:5000").rstrip("/")

_client = pymongo.MongoClient(MONGO_URI)
db = _client[DB_NAME]
