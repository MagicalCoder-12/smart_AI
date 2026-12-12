"""Duplicate fingerprint and local/vision field comparison."""
from __future__ import annotations

import hashlib
import re
from typing import Any

from .validation import value


def _normalise(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().upper()


def fingerprint(fields: dict[str, Any]) -> str:
    """Vendor + invoice number + total + date, normalised and hashed."""
    total = value(fields, "grand_total")
    total_text = f"{float(total):.2f}" if isinstance(total, (int, float)) else "UNKNOWN"
    parts = [
        _normalise(value(fields, "vendor")),
        _normalise(value(fields, "invoice_number")),
        total_text,
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


COMPARE_FIELDS = (
    "vendor",
    "invoice_number",
    "invoice_date",
    "due_date",
    "supplier_vat",
    "currency",
    "subtotal",
    "tax",
    "grand_total",
)


def compare(local: dict[str, Any], vision: dict[str, Any]) -> list[str]:
    """Return human-readable disagreements between the two extractors."""
    out: list[str] = []
    for key in COMPARE_FIELDS:
        local_value = value(local, key)
        vision_value = value(vision, key)
        if local_value in (None, "") or vision_value in (None, ""):
            continue
        if isinstance(local_value, (int, float)) and isinstance(vision_value, (int, float)):
            same = abs(local_value - vision_value) <= 0.01
        else:
            same = _normalise(local_value) == _normalise(vision_value)
        if not same:
            out.append(f"{key}: local={local_value!r}, vision={vision_value!r}")

    local_items = local.get("line_items") or []
    vision_items = vision.get("line_items") or []
    if local_items and vision_items:
        local_sum = round(sum(float(i.get("total") or 0) for i in local_items), 2)
        vision_sum = round(sum(float(i.get("total") or 0) for i in vision_items), 2)
        if abs(local_sum - vision_sum) > 0.01:
            out.append(f"line item totals: local={local_sum}, vision={vision_sum}")
    return out
