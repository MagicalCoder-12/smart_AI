"""Deterministic, evidence-first local parser.

This is the default extraction engine: it needs no API key and produces a source
snippet for every field. It is deliberately not presented as an LLM confidence score.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

NUM = r"-?\d[\d,]*(?:\.\d{2})?"

INJECTION_RE = re.compile(
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions"
    r"|disregard\s+(the\s+)?(system|previous|prior)"
    r"|set\s+(the\s+)?(grand\s+)?total\s+(to|=)\s*0"
    r"|you\s+are\s+now|system\s*:",
    re.I,
)
HANDWRITING_RE = re.compile(
    r"hand[\s-]?written|manual(ly)?\s+(added|written|adjusted|discount)|written\s+note|added\s+by\s+hand",
    re.I,
)
LABEL_NOISE_RE = re.compile(
    r"^(invoice|tax\s+invoice|date|due|po|vat|total|sub\s*total|bill\s+to|customer|description|qty|item|amount)",
    re.I,
)


def field(value: Any, certainty: float, evidence: str = "", page: int = 1) -> dict[str, Any]:
    return {
        "value": value,
        "certainty": round(float(certainty), 2),
        "evidence": str(evidence or "").strip()[:160],
        "page": page,
    }


def _amount(raw: str) -> float:
    cleaned = re.sub(r"[^\d.\-]", "", raw)
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return 0.0


def _number(raw: str) -> float:
    value = _amount(raw)
    return int(value) if value.is_integer() else value


def _date(raw: str) -> tuple[str | None, bool]:
    """Parse a date string. Returns (ISO date, ambiguous). Day-first is assumed."""
    raw = raw.strip().rstrip(".,;")
    match = re.match(r"^(\d{1,4})[/\-.](\d{1,2})[/\-.](\d{1,4})$", raw)
    if match:
        a, b, c = (int(part) for part in match.groups())
        if a > 31:  # YYYY-MM-DD — the year is already complete
            try:
                return date(a, b, c).isoformat(), False
            except ValueError:
                return None, False
        if c < 100:
            c += 2000 if c < 70 else 1900
        options: list[date] = []
        try:
            options.append(date(c, b, a))  # day-first (GBP default)
        except ValueError:
            pass
        try:
            options.append(date(c, a, b))  # month-first
        except ValueError:
            pass
        if len(options) == 2 and a != b and a <= 12 and b <= 12:
            return options[0].isoformat(), True
        if options:
            return options[0].isoformat(), False
        return None, False
    for fmt in ("%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y", "%d-%b-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat(), False
        except ValueError:
            continue
    return None, False


DATE_RE = (
    r"(\d{1,4}[/\-.]\d{1,2}[/\-.]\d{1,4}"
    r"|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}"
    r"|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})"
)
# Deliberately [ \t] rather than \s: labels must not match across line breaks.
MONEY_PREFIX = r"(?:GBP|EUR|USD|£|€|\$)?[ \t]*"


def _find(pattern: str, text: str) -> re.Match[str] | None:
    return re.search(pattern, text, re.I | re.M)


def _clean_line(line: str) -> str:
    cleaned = re.sub(r"[£€$]", " ", line)
    cleaned = re.sub(r"\b(GBP|EUR|USD)\b", " ", cleaned, flags=re.I)
    return re.sub(r"\s+", " ", cleaned).strip()


def _parse_items(text: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    in_table = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.search(r"description", line, re.I) and re.search(r"qty|quantity", line, re.I):
            in_table = True
            continue
        if re.match(r"^(sub\s*total|grand\s*total|total|vat|tax|amount\s+due|balance)", line, re.I):
            in_table = False
            continue
        if not in_table:
            continue
        cleaned = _clean_line(line)
        nums = re.findall(NUM, cleaned)
        if len(nums) < 2:
            continue
        description = re.split(r"\d", cleaned, maxsplit=1)[0].strip(" -|:")
        if len(description) < 2 or LABEL_NOISE_RE.match(description):
            continue
        if len(nums) >= 3:
            quantity, unit_price, total = (_number(nums[-3]), _amount(nums[-2]), _amount(nums[-1]))
            certainty = 0.95
        else:
            quantity, unit_price, total = 1, _amount(nums[-2]), _amount(nums[-1])
            certainty = 0.82
        items.append(
            {
                "description": description,
                "quantity": quantity,
                "unit_price": unit_price,
                "total": total,
                "certainty": certainty,
                "evidence": line[:160],
                "page": 1,
            }
        )
    if not items:
        # Fallback for layouts with no header row.
        for raw in text.splitlines():
            line = raw.strip()
            if re.match(r"^(sub\s*total|grand\s*total|total|vat|tax|amount\s+due|balance|invoice|date|due)", line, re.I):
                continue
            cleaned = _clean_line(line)
            nums = re.findall(NUM, cleaned)
            if len(nums) < 3:
                continue
            description = re.split(r"\d", cleaned, maxsplit=1)[0].strip(" -|:")
            if len(description) < 2:
                continue
            items.append(
                {
                    "description": description,
                    "quantity": _number(nums[-3]),
                    "unit_price": _amount(nums[-2]),
                    "total": _amount(nums[-1]),
                    "certainty": 0.80,
                    "evidence": line[:160],
                    "page": 1,
                }
            )
    return items


def parse(text: str, ocr_used: bool = False) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    ambiguous: list[str] = []

    # Vendor
    match = _find(
        r"(?:supplier|vendor|billed[ \t]+by|from)[ \t]*[:#][ \t]*([^:\n]+?)"
        r"(?=[ \t]{2,}|[ \t]+VAT\b|[ \t]+Invoice\b| *$)",
        text,
    )
    if match:
        fields["vendor"] = field(match.group(1).strip(" -|:")[:100], 0.97, match.group(0))
    else:
        vendor = ""
        for line in lines:
            if len(line) < 3 or LABEL_NOISE_RE.match(line):
                continue
            if re.search(r"\d\s*[£€$]", line):
                continue
            vendor = line[:100]
            break
        fields["vendor"] = field(vendor, 0.72 if vendor else 0.0, vendor)

    # Invoice number
    match = _find(
        r"invoice[ \t]*(?:no\.?|number|num|#)[ \t]*[:#]?[ \t]*([A-Za-z0-9][A-Za-z0-9\-/_]{2,})", text
    )
    if match:
        fields["invoice_number"] = field(match.group(1).strip(".,"), 0.98, match.group(0))
    else:
        fields["invoice_number"] = field(None, 0.0, "")

    # Dates
    for key, pattern, certainty in (
        ("invoice_date", rf"(?:invoice[ \t]*date|date[ \t]*of[ \t]*invoice|issue[ \t]*date)[ \t]*[:#]?[ \t]*{DATE_RE}", 0.97),
        ("due_date", rf"(?:due[ \t]*date|payment[ \t]*due|due[ \t]*by|pay[ \t]*by)[ \t]*[:#]?[ \t]*{DATE_RE}", 0.97),
    ):
        match = _find(pattern, text)
        if match:
            iso, is_ambiguous = _date(match.group(1))
            if is_ambiguous:
                ambiguous.append(key)
            certainty = 0.55 if is_ambiguous else certainty
            fields[key] = field(iso, certainty if iso else 0.0, match.group(0))
        else:
            fields[key] = field(None, 0.0, "")

    # Currency
    if "£" in text:
        currency, evidence = "GBP", "£"
    elif "€" in text:
        currency, evidence = "EUR", "€"
    elif "$" in text:
        currency, evidence = "USD", "$"
    else:
        match = _find(r"\b(GBP|EUR|USD)\b", text)
        currency, evidence = (match.group(1).upper(), match.group(0)) if match else (None, "")
    fields["currency"] = field(currency, 0.98 if evidence in ("£", "€", "$") else (0.85 if currency else 0.0), evidence)

    # Supplier VAT / tax registration number
    match = _find(
        r"(?:VAT(?:[ \t]*(?:reg(?:istration)?|no\.?|number))?[ \t]*[:#]?[ \t]*)(GB[ \t]?\d{9}|[A-Z]{2}[ \t]?\d{8,12})",
        text,
    )
    fields["supplier_vat"] = field(match.group(1).replace(" ", ""), 0.96, match.group(0)) if match else field(None, 0.0, "")

    # Purchase order reference
    match = _find(r"PO[ \t]*(?:number|no\.?|#)?[ \t]*[:#]?[ \t]*([A-Z0-9][A-Z0-9\-/_]{2,})", text)
    fields["po_reference"] = field(match.group(1).strip(".,"), 0.90, match.group(0)) if match else field(None, 0.0, "")

    # Totals: take the last labelled amount (usually the final total).
    grand_matches = re.findall(
        rf"(?:grand[ \t]*total|total[ \t]*due|amount[ \t]+due|balance[ \t]+due|(?<!sub)\btotal)[ \t]*[:#]?[ \t]*{MONEY_PREFIX}([\d,]+(?:\.\d{{2}})?)\b",
        text,
        re.I,
    )
    fields["grand_total"] = (
        field(_amount(grand_matches[-1]), 0.98, f"Total {grand_matches[-1]}")
        if grand_matches
        else field(None, 0.0, "")
    )

    subtotal_matches = re.findall(
        rf"sub[ \t]*total[ \t]*[:#]?[ \t]*{MONEY_PREFIX}([\d,]+(?:\.\d{{2}})?)\b", text, re.I
    )
    fields["subtotal"] = (
        field(_amount(subtotal_matches[-1]), 0.98, f"Subtotal {subtotal_matches[-1]}")
        if subtotal_matches
        else field(None, 0.0, "")
    )

    tax_matches = re.findall(
        rf"\b(?:VAT|tax)(?:[ \t]*\([ \t]*\d+(?:\.\d+)?[ \t]*%[ \t]*\))?[ \t]*[:#]?[ \t]*{MONEY_PREFIX}([\d,]+(?:\.\d{{2}})?)\b",
        text,
        re.I,
    )
    fields["tax"] = (
        field(_amount(tax_matches[-1]), 0.97, f"VAT/Tax {tax_matches[-1]}")
        if tax_matches
        else field(None, 0.0, "")
    )

    fields["line_items"] = _parse_items(text)

    return {
        "fields": fields,
        "ambiguous_dates": ambiguous,
        "injection_detected": bool(INJECTION_RE.search(text)),
        "handwritten_note_detected": bool(HANDWRITING_RE.search(text)),
        "ocr_used": ocr_used,
        "parse_notes": [],
    }
