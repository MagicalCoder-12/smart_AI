"""Probe Groq chat endpoint with candidate vision models. Never prints the key."""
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

URL = "https://api.groq.com/openai/v1/chat/completions"
CANDIDATES = (
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "llama-4-scout-17b-16e-instruct",
    "meta-llama/llama-4-maverick-17b-128e-instruct",
    "llama-3.3-70b-versatile",
)

for model in CANDIDATES:
    payload = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": "Reply with OK"}],
            "max_tokens": 5,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) InvoiceReader/2.0",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.load(response)
        print(f"OK   {model}: {body['choices'][0]['message']['content'][:40]!r}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:180]
        print(f"FAIL {model}: HTTP {exc.code} {detail}")
    except Exception as exc:
        print(f"FAIL {model}: {type(exc).__name__}")
