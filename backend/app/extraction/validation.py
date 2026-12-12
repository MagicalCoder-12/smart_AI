"""Deterministic validation and the review verdict.

The verdict is driven by arithmetic, completeness, ambiguity, evidence and
duplicates — never by a model's own estimate of its confidence.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from .. import config

REQUIRED = (
    "vendor",
    "invoice_number",
    "invoice_date",
    "due_date",
    "grand_total",
    "currency",
    "line_items",
)
TOLERANCE = 0.01
OPTIONAL_FIELDS = ("supplier_vat", "po_reference")


def value(fields: dict[str, Any], key: str) -> Any:
    item = fields.get(key)
    return item.get("value") if isinstance(item, dict) else None


def _iso(raw: Any) -> date | None:
    try:
        return date.fromisoformat(str(raw))
    except (ValueError, TypeError):
        return None


def _money(raw: Any) -> float | None:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return round(float(raw), 2)
    return None


def _duplicate_label(duplicate: dict[str, Any]) -> str:
    """Human-readable identity for a possible duplicate — never just the row id."""
    parts: list[str] = []
    vendor = duplicate.get("vendor")
    invoice_number = duplicate.get("invoice_number")
    total = duplicate.get("total")
    if vendor:
        parts.append(str(vendor))
    if invoice_number:
        parts.append(str(invoice_number))
    if isinstance(total, (int, float)):
        parts.append(f"{float(total):,.2f}")
    label = " — ".join(parts) if parts else "another invoice"
    reference = duplicate.get("reference")
    if reference and reference not in label:
        label = f"{label} ({reference})"
    return label


def validate(
    fields: dict[str, Any],
    *,
    ocr_used: bool = False,
    ambiguous_dates: list[str] | None = None,
    injection_detected: bool = False,
    handwritten_note_detected: bool = False,
    disagreements: list[str] | None = None,
    duplicate: dict[str, Any] | None = None,
    local_doubt_fields: list[str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    reasons: list[str] = []
    checks: dict[str, Any] = {}
    items = fields.get("line_items") or []
    subtotal = _money(value(fields, "subtotal"))
    tax = _money(value(fields, "tax"))
    total = _money(value(fields, "grand_total"))

    # 1. Line items add up to the subtotal.
    if items and subtotal is not None:
        item_sum = round(sum(_money(i.get("total")) or 0.0 for i in items), 2)
        checks["line_items_sum_matches_subtotal"] = abs(item_sum - subtotal) <= TOLERANCE
        if not checks["line_items_sum_matches_subtotal"]:
            reasons.append(f"Line items total {item_sum:.2f} but subtotal says {subtotal:.2f}")
    else:
        checks["line_items_sum_matches_subtotal"] = False
        if not items:
            reasons.append("No line items found")
        if subtotal is None:
            reasons.append("Subtotal missing or unreadable")

    # 2. Each line's quantity × unit price equals its line total.
    bad_lines: list[int] = []
    for index, item in enumerate(items, start=1):
        quantity, unit_price, line_total = (
            _money(item.get("quantity")),
            _money(item.get("unit_price")),
            _money(item.get("total")),
        )
        if quantity is None or unit_price is None or line_total is None:
            bad_lines.append(index)
        elif abs(quantity * unit_price - line_total) > TOLERANCE:
            bad_lines.append(index)
    checks["line_totals_match_qty_x_price"] = not bad_lines
    if bad_lines:
        reasons.append(f"Line total arithmetic does not add up on line(s) {', '.join(map(str, bad_lines))}")

    # 3. Subtotal + tax = grand total.
    if subtotal is not None and tax is not None and total is not None:
        checks["subtotal_plus_tax_equals_total"] = abs(subtotal + tax - total) <= TOLERANCE
        if not checks["subtotal_plus_tax_equals_total"]:
            reasons.append(f"Subtotal + tax = {subtotal + tax:.2f} but total says {total:.2f}")
    else:
        checks["subtotal_plus_tax_equals_total"] = False
        if tax is None:
            reasons.append("Tax/VAT amount missing or unreadable")
        if total is None:
            reasons.append("Grand total missing or unreadable")

    # 4. Dates parse and are ordered.
    invoice_date, due_date = _iso(value(fields, "invoice_date")), _iso(value(fields, "due_date"))
    dates_ok = invoice_date is not None and due_date is not None
    if dates_ok and due_date < invoice_date:
        dates_ok = False
        reasons.append("Due date is before the invoice date")
    if invoice_date is None:
        reasons.append("Invoice date missing or unreadable")
    if due_date is None:
        reasons.append("Due date missing or unreadable")
    checks["dates_valid_and_ordered"] = dates_ok

    # 5. Required fields.
    missing = [
        key
        for key in REQUIRED
        if (not items if key == "line_items" else value(fields, key) in (None, "", []))
    ]
    checks["required_fields_present"] = not missing
    if missing:
        reasons.append("Missing required fields: " + ", ".join(missing))

    # 6. Every value needs evidence and sufficient certainty.
    unverified: list[str] = []
    for key, item in fields.items():
        if key == "line_items":
            for index, line in enumerate(items, start=1):
                if (line.get("certainty") or 0) < config.MIN_CERTAINTY or not line.get("evidence"):
                    unverified.append(f"line_items[{index}]")
            continue
        if not isinstance(item, dict):
            continue
        if key in OPTIONAL_FIELDS and item.get("value") in (None, ""):
            continue  # an absent optional field is not a problem
        if (item.get("certainty") or 0) < config.MIN_CERTAINTY or not item.get("evidence"):
            unverified.append(key)
    checks["all_values_have_evidence"] = not unverified
    if unverified:
        reasons.append("Unverified values (low certainty or no source text): " + ", ".join(unverified))

    # AI agreement must not erase doubt raised by the deterministic local parser.
    checks["local_doubt_fields"] = list(local_doubt_fields or [])
    for key in local_doubt_fields or []:
        reasons.append(f"Local parser was uncertain about {key} — confirm even if AI agreed")

    # 7. Ambiguities and document-level warnings.
    checks["ambiguous_dates"] = list(ambiguous_dates or [])
    if ambiguous_dates:
        reasons.append("Ambiguous date format (e.g. 03/04) — confirm day vs month")

    checks["injection_text_detected"] = bool(injection_detected)
    if injection_detected:
        reasons.append("Instruction-like text inside the invoice — ignored as data; check manually")

    checks["handwritten_note_detected"] = bool(handwritten_note_detected)
    if handwritten_note_detected:
        reasons.append("Handwritten/manual note detected — amounts must be checked by a human")

    checks["extractor_disagreements"] = list(disagreements or [])
    for item in disagreements or []:
        reasons.append(f"Extractors disagree: {item}")

    checks["ocr_used"] = bool(ocr_used)
    if ocr_used:
        reasons.append("Values came from OCR on a scan — compare with the image")

    # 8. Duplicate payment risk.
    checks["duplicate"] = duplicate
    if duplicate:
        reasons.append(
            f"Possible duplicate of {_duplicate_label(duplicate)} "
            f"(status {duplicate.get('status', 'unknown')}, seen {duplicate.get('seen_at', 'unknown')})"
        )

    # 9. Value threshold.
    checks["high_value"] = total is not None and total >= config.HIGH_VALUE_THRESHOLD
    if checks["high_value"]:
        reasons.append(
            f"High-value invoice ({total:.2f} ≥ {config.HIGH_VALUE_THRESHOLD:.2f}) — needs a second person"
        )

    decision = "safe_to_approve" if not reasons else "needs_review"
    return checks, {"decision": decision, "reasons": reasons}
