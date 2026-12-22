"""All settings come from environment variables (see .env.example)."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def database_url() -> str:
    url = os.getenv("DATABASE_URL") or f"sqlite:///{ROOT / 'twiggy.db'}"
    # Neon/Supabase give "postgresql://..."; tell SQLAlchemy to use psycopg 3.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


DATA_DIR = ROOT / "data"
STATIC_DIR = ROOT / "frontend" / "dist"
PORT = int(os.getenv("PORT", "8000"))
MCP_URL = os.getenv("MCP_URL") or f"http://127.0.0.1:{PORT}/mcp"

LLM_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_MODEL = os.getenv("OPENROUTER_MODEL", "deepseek/deepseek-v4.1-flash")

ENFORCE_HOURS = os.getenv("ENFORCE_HOURS", "1") == "1"
SIM_STEP_SECONDS = int(os.getenv("SIM_STEP_SECONDS", "20"))
CONFIRMATION_TTL_SECONDS = int(os.getenv("CONFIRMATION_TTL_SECONDS", "600"))
HIGH_VALUE_LIMIT = 2000
TOKEN_TTL_DAYS = 60
