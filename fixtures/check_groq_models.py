"""List model IDs visible to the configured Groq key. Never prints the key."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
key = os.getenv("INVOICE_AI_API_KEY") or os.getenv("OPENAI_API_KEY")
if not key:
    print("No API key configured")
    raise SystemExit(0)

request = urllib.request.Request(
    "https://api.groq.com/openai/v1/models",
    headers={
        "Authorization": f"Bearer {key}",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) InvoiceReader/2.0",
        "Accept": "application/json",
    },
)
try:
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
except urllib.error.HTTPError as exc:
    print(f"HTTP ERROR {exc.code}: {exc.reason}")
    raise SystemExit(1)
except Exception as exc:
    print(f"ERROR {type(exc).__name__}")
    raise SystemExit(1)

print("MODELS AVAILABLE TO THIS KEY:")
for model in sorted(item["id"] for item in body.get("data", [])):
    print(" -", model)
