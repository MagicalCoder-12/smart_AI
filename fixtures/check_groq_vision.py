"""Check whether the configured Groq model accepts image input. Never prints the key."""
from __future__ import annotations

import base64
import io
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
key = os.getenv("INVOICE_AI_API_KEY") or os.getenv("OPENAI_API_KEY")
model = os.getenv("INVOICE_AI_MODEL", "qwen/qwen3.8-27b")
image = Image.new("RGB", (64, 64), "white")
buffer = io.BytesIO()
image.save(buffer, format="PNG")
data_url = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()

payload = json.dumps(
    {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Describe this image in one word."},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
        "max_tokens": 10,
    }
).encode()

request = urllib.request.Request(
    "https://api.groq.com/openai/v1/chat/completions",
    data=payload,
    headers={
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) InvoiceReader/2.0",
    },
)
try:
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    print(f"VISION OK for {model}: {body['choices'][0]['message']['content'][:60]!r}")
except urllib.error.HTTPError as exc:
    print(f"VISION FAIL for {model}: HTTP {exc.code} {exc.read().decode('utf-8', errors='replace')[:300]}")
except Exception as exc:
    print(f"VISION FAIL for {model}: {type(exc).__name__}")
