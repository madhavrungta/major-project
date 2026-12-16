import os
import math
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
configured_data_dir = Path(os.environ.get("PROOFTRAIL_DATA_DIR", ".data")).expanduser()
DATA_DIR = configured_data_dir if configured_data_dir.is_absolute() else PROJECT_ROOT / configured_data_dir
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
DOCUMENT_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
EVIDENCE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".wav", ".mp3", ".m4a", ".mp4", ".mov"}
ALLOWED_EXTENSIONS = DOCUMENT_EXTENSIONS | EVIDENCE_EXTENSIONS
DEFAULT_CORS_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_PUBLISHABLE_KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY", os.environ.get("SUPABASE_ANON_KEY", "")).strip()
SUPABASE_BUCKET = os.environ.get("SUPABASE_STORAGE_BUCKET", "prooftrail-private").strip()
SUPABASE_REQUEST_TIMEOUT_SECONDS = 30.0
INDIANKANOON_API_TOKEN = os.environ.get("INDIANKANOON_API_TOKEN", "").strip()
INDIANKANOON_API_BASE_URL = "https://api.indiankanoon.org"
INDIANKANOON_SEARCH_TIMEOUT_SECONDS = 12.0
LEGAL_DOCUMENT_MAX_PARAGRAPHS = 5000
LEGAL_CONTEXT_MAX_CHARS = 48_000
LLM_PROVIDER = os.environ.get("PROOFTRAIL_LLM_PROVIDER", "openai-compatible").strip().lower()
LLM_BASE_URL = os.environ.get("PROOFTRAIL_LLM_BASE_URL", "").strip().rstrip("/")
LLM_API_KEY = os.environ.get("PROOFTRAIL_LLM_API_KEY", "").strip()
LLM_MODEL = os.environ.get("PROOFTRAIL_LLM_MODEL", "").strip()
TRANSCRIPTION_MODEL = os.environ.get("PROOFTRAIL_TRANSCRIPTION_MODEL", "").strip()
LLM_FALLBACK_BASE_URL = os.environ.get("PROOFTRAIL_LLM_FALLBACK_BASE_URL", "").strip().rstrip("/")
LLM_FALLBACK_API_KEY = os.environ.get("PROOFTRAIL_LLM_FALLBACK_API_KEY", "").strip()
LLM_FALLBACK_MODEL = os.environ.get("PROOFTRAIL_LLM_FALLBACK_MODEL", "").strip()
LLM_EMBEDDING_MODEL = os.environ.get("PROOFTRAIL_LLM_EMBEDDING_MODEL", "").strip()
LLM_TIMEOUT_SECONDS = float(os.environ.get("PROOFTRAIL_LLM_TIMEOUT_SECONDS", "45"))
LLM_INPUT_COST_PER_1K_USD = os.environ.get("PROOFTRAIL_LLM_INPUT_COST_PER_1K_USD", "").strip()
LLM_OUTPUT_COST_PER_1K_USD = os.environ.get("PROOFTRAIL_LLM_OUTPUT_COST_PER_1K_USD", "").strip()
APP_ENV = os.environ.get("APP_ENV", "development").strip().lower()
_default_mode = "supabase" if SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY else "local-development"
STORAGE_MODE = os.environ.get("PROOFTRAIL_STORAGE_MODE", _default_mode).strip().lower()
PUBLIC_RESEARCH_ENABLED = os.environ.get("PROOFTRAIL_PUBLIC_RESEARCH_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
PUBLIC_SOURCE_TERMS_CONFIRMED = os.environ.get("PROOFTRAIL_PUBLIC_SOURCE_TERMS_CONFIRMED", "false").strip().lower() in {"1", "true", "yes"}
PUBLIC_RESEARCH_HASH_KEY = os.environ.get("PROOFTRAIL_PUBLIC_RESEARCH_HASH_KEY", "").strip()
PUBLIC_RESEARCH_DAILY_LIMIT = 10
def _float_setting(name: str, default: str) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return math.nan


PUBLIC_RESEARCH_MAX_REQUEST_COST_USD = _float_setting("PROOFTRAIL_PUBLIC_MAX_REQUEST_COST_USD", "0.20")
PUBLIC_RESEARCH_DAILY_BUDGET_USD = _float_setting("PROOFTRAIL_PUBLIC_DAILY_BUDGET_USD", "1.00")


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


def public_research_configured() -> bool:
    return bool(
        PUBLIC_RESEARCH_ENABLED
        and PUBLIC_SOURCE_TERMS_CONFIRMED
        and INDIANKANOON_API_TOKEN
        and llm_configured()
        and SUPABASE_URL
        and SUPABASE_PUBLISHABLE_KEY
        and PUBLIC_RESEARCH_HASH_KEY
        and LLM_INPUT_COST_PER_1K_USD
        and LLM_OUTPUT_COST_PER_1K_USD
        and public_request_cost_reservation() is not None
    )


def public_request_cost_reservation() -> float | None:
    try:
        input_rate = float(LLM_INPUT_COST_PER_1K_USD)
        output_rate = float(LLM_OUTPUT_COST_PER_1K_USD)
    except (TypeError, ValueError):
        return None
    if (
        input_rate < 0 or output_rate < 0
        or not all(map(math.isfinite, (input_rate, output_rate, PUBLIC_RESEARCH_MAX_REQUEST_COST_USD, PUBLIC_RESEARCH_DAILY_BUDGET_USD)))
        or PUBLIC_RESEARCH_MAX_REQUEST_COST_USD < 0 or PUBLIC_RESEARCH_MAX_REQUEST_COST_USD > 0.20
        or PUBLIC_RESEARCH_DAILY_BUDGET_USD <= 0 or PUBLIC_RESEARCH_DAILY_BUDGET_USD > 1.0
    ):
        return None
    # Reserve for a bounded ~12k-token prompt plus the 1.2k output cap.
    estimate = round(12 * input_rate + 1.2 * output_rate, 6)
    if estimate > PUBLIC_RESEARCH_MAX_REQUEST_COST_USD:
        return None
    return estimate


def transcription_configured() -> bool:
    return bool(LLM_BASE_URL and LLM_API_KEY and TRANSCRIPTION_MODEL)
