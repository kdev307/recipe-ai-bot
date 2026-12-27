import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Always use the root .env, whatever directory the app is started from.
load_dotenv(PROJECT_ROOT / ".env")

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
# Optional Google sign-in. The button is hidden unless all three are set.
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URL = os.getenv("GOOGLE_REDIRECT_URL")
# Where the interface runs: allowed to call the API, and where sign-in returns to.
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")

SPOONACULAR_API_KEY = os.getenv("SPOONACULAR_API_KEY")
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{PROJECT_ROOT / 'chat_history.db'}")

# Set to true when serving over HTTPS, so the session cookie is never sent in the clear.
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
# Stop below the real daily quota (50 on the free plan): one search can cost a few points.
SPOONACULAR_DAILY_POINTS = float(os.getenv("SPOONACULAR_DAILY_POINTS", "45"))
# Spoonacular requires written permission to cache, and allows at most one hour.
RECIPE_CACHE_SECONDS = min(int(os.getenv("RECIPE_CACHE_SECONDS", "0")), 3600)
# Each chat makes two Groq calls, and free Groq keys may allow only 10 a minute.
SESSION_REQUESTS_PER_MINUTE = int(os.getenv("SESSION_REQUESTS_PER_MINUTE", "5"))
IP_REQUESTS_PER_MINUTE = int(os.getenv("IP_REQUESTS_PER_MINUTE", "20"))
IP_REQUESTS_PER_DAY = int(os.getenv("IP_REQUESTS_PER_DAY", "100"))
