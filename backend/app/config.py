import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
configured_data_dir = Path(os.environ.get("PROOFTRAIL_DATA_DIR", ".data")).expanduser()
DATA_DIR = configured_data_dir if configured_data_dir.is_absolute() else PROJECT_ROOT / configured_data_dir
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
DEFAULT_CORS_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_PUBLISHABLE_KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY", os.environ.get("SUPABASE_ANON_KEY", ""))
SUPABASE_BUCKET = os.environ.get("SUPABASE_STORAGE_BUCKET", "prooftrail-private")
SUPABASE_REQUEST_TIMEOUT_SECONDS = 30.0
INDIANKANOON_API_TOKEN = os.environ.get("INDIANKANOON_API_TOKEN", "").strip()
INDIANKANOON_API_BASE_URL = "https://api.indiankanoon.org"
INDIANKANOON_SEARCH_TIMEOUT_SECONDS = 12.0
LEGAL_DOCUMENT_MAX_PARAGRAPHS = 5000
LEGAL_CONTEXT_MAX_CHARS = 48_000
LLM_PROVIDER = os.environ.get("PROOFTRAIL_LLM_PROVIDER", "openai-compatible").strip().lower()
LLM_BASE_URL = os.environ.get("PROOFTRAIL_LLM_BASE_URL", "").rstrip("/")
LLM_API_KEY = os.environ.get("PROOFTRAIL_LLM_API_KEY", "").strip()
LLM_MODEL = os.environ.get("PROOFTRAIL_LLM_MODEL", "").strip()
LLM_FALLBACK_BASE_URL = os.environ.get("PROOFTRAIL_LLM_FALLBACK_BASE_URL", "").rstrip("/")
LLM_FALLBACK_API_KEY = os.environ.get("PROOFTRAIL_LLM_FALLBACK_API_KEY", "").strip()
LLM_FALLBACK_MODEL = os.environ.get("PROOFTRAIL_LLM_FALLBACK_MODEL", "").strip()
LLM_EMBEDDING_MODEL = os.environ.get("PROOFTRAIL_LLM_EMBEDDING_MODEL", "").strip()
LLM_TIMEOUT_SECONDS = float(os.environ.get("PROOFTRAIL_LLM_TIMEOUT_SECONDS", "45"))
LLM_INPUT_COST_PER_1K_USD = os.environ.get("PROOFTRAIL_LLM_INPUT_COST_PER_1K_USD", "").strip()
LLM_OUTPUT_COST_PER_1K_USD = os.environ.get("PROOFTRAIL_LLM_OUTPUT_COST_PER_1K_USD", "").strip()
APP_ENV = os.environ.get("APP_ENV", "development").strip().lower()
_default_mode = "supabase" if SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY else "local-development"
STORAGE_MODE = os.environ.get("PROOFTRAIL_STORAGE_MODE", _default_mode).strip().lower()


def cors_origins() -> list[str]:
    configured = os.environ.get("PROOFTRAIL_CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
    return [origin.strip() for origin in configured.split(",") if origin.strip()]


def configuration_error() -> str | None:
    if STORAGE_MODE not in {"local-development", "supabase"}:
        return "PROOFTRAIL_STORAGE_MODE must be local-development or supabase."
    if STORAGE_MODE == "supabase" and not SUPABASE_URL:
        return "SUPABASE_URL is required when PROOFTRAIL_STORAGE_MODE=supabase."
    if STORAGE_MODE == "supabase" and not SUPABASE_PUBLISHABLE_KEY:
        return "SUPABASE_PUBLISHABLE_KEY is required when PROOFTRAIL_STORAGE_MODE=supabase."
    if APP_ENV in {"prod", "production"} and STORAGE_MODE != "supabase":
        return "PROOFTRAIL_STORAGE_MODE must be supabase when APP_ENV is production."
    return None


def llm_configured() -> bool:
    return bool(LLM_BASE_URL and LLM_API_KEY and LLM_MODEL)


def embeddings_configured() -> bool:
    return llm_configured() and bool(LLM_EMBEDDING_MODEL)
