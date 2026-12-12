"""Configuration. All sensitive values come from environment variables."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
# Read the repo-root .env first, then an optional backend/.env override.
load_dotenv(BASE_DIR.parent / ".env")
load_dotenv(BASE_DIR / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))
UPLOAD_DIR = DATA_DIR / "uploads"
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(DATA_DIR / "invoices.db")))
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
MAX_PAGES_FOR_VISION = int(os.getenv("MAX_PAGES_FOR_VISION", "3"))

# Tesseract is auto-detected on PATH and common Windows locations; override with TESSERACT_CMD.
TESSERACT_CMD = os.getenv("TESSERACT_CMD", "").strip()
TESSERACT_PSM = os.getenv("TESSERACT_PSM", "6").strip()
ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}

# Certainty below this forces review. This is NOT an LLM self-confidence score.
MIN_CERTAINTY = float(os.getenv("MIN_CERTAINTY", "0.85"))
HIGH_VALUE_THRESHOLD = float(os.getenv("HIGH_VALUE_THRESHOLD", "5000"))

# local | vision | auto. With a key, "auto" and "vision" both use the AI extractor.
EXTRACTION_MODE = os.getenv("EXTRACTION_MODE", "auto").strip().lower()

# OpenAI-compatible provider (OpenAI, Groq, OpenRouter, Together, vLLM, ...).
AI_PROVIDER = os.getenv("INVOICE_AI_PROVIDER", "openai_compatible").strip().lower()
AI_API_KEY = (
    os.getenv("INVOICE_AI_API_KEY")
    or os.getenv("OPENAI_API_KEY")
    or ""
).strip()
AI_BASE_URL = (
    os.getenv("INVOICE_AI_BASE_URL")
    or os.getenv("OPENAI_BASE_URL")
    or "https://api.openai.com/v1"
).rstrip("/")
AI_MODEL = os.getenv("INVOICE_AI_MODEL", "gpt-4o-mini")
AI_TIMEOUT = int(os.getenv("AI_TIMEOUT", "120"))
AI_MAX_RETRIES = int(os.getenv("AI_MAX_RETRIES", "4"))
AI_TEMPERATURE = float(os.getenv("AI_TEMPERATURE", "0"))
# Some OpenAI-compatible gateways (e.g. Groq/Cloudflare) reject requests without a UA.
AI_USER_AGENT = os.getenv(
    "AI_USER_AGENT", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) InvoiceReader/2.0"
)
# When true, AI runs only if the local parser flagged the invoice for review.
AI_ONLY_WHEN_UNCERTAIN = os.getenv("AI_ONLY_WHEN_UNCERTAIN", "false").strip().lower() in (
    "1", "true", "yes"
)

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000"
    ).split(",")
    if origin.strip()
]

UPLOAD_RATE_LIMIT = int(os.getenv("UPLOAD_RATE_LIMIT", "30"))  # per minute per IP
