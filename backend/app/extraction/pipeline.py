"""Extraction orchestration and re-validation after clerk corrections."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .. import config, db
from . import documents, duplicate, heuristic, validation, vision


def _is_rate_limit(message: str) -> bool:
    text = message.lower()
    return "429" in text or "too many requests" in text or "rate limit" in text


def _collect_local_doubt(fields: dict[str, Any]) -> list[str]:
    """Fields the deterministic parser could not confirm — AI must not erase these."""
    doubt: list[str] = []
    for key, item in fields.items():
        if key == "line_items":
            for index, line in enumerate(item or []):
                if (line.get("certainty") or 0) < config.MIN_CERTAINTY:
                    doubt.append(f"line_items[{index}]")
        elif (
            isinstance(item, dict)
            and item.get("value") not in (None, "")
            and (item.get("certainty") or 0) < config.MIN_CERTAINTY
        ):
            doubt.append(key)
    return doubt


def extract_document(path: str | Path, filename: str) -> dict[str, Any]:
    document = documents.load_document(path)
    local = heuristic.parse(document.text, document.ocr_used)
    fields = local["fields"]
    local_doubt = _collect_local_doubt(fields)

    injection = bool(local["injection_detected"])
    handwritten = bool(local["handwritten_note_detected"])
    ambiguous = list(local["ambiguous_dates"])
    disagreements: list[str] = []
    warnings: list[str] = []
    mode = "local"

    wants_ai = config.EXTRACTION_MODE in ("vision", "ai") or (
        config.EXTRACTION_MODE == "auto" and bool(config.AI_API_KEY)
    )
    ai_used = False
    ai_skipped_reason = ""
    if wants_ai and config.AI_ONLY_WHEN_UNCERTAIN:
        # Cost-saving mode: only ask the model when the local parse is uncertain.
        _, local_verdict = validation.validate(
            fields,
            ocr_used=document.ocr_used,
            ambiguous_dates=ambiguous,
            injection_detected=injection,
            handwritten_note_detected=handwritten,
            local_doubt_fields=local_doubt,
        )
        if local_verdict["decision"] == "safe_to_approve":
            wants_ai = False
            ai_skipped_reason = "local checks passed"

    if wants_ai:
        try:
            ai_fields = vision.extract(document, document.text)
            safety = ai_fields.pop("_safety", {})
            injection = bool(safety.get("injection_detected", injection))
            handwritten = bool(safety.get("handwritten_note_detected", handwritten))
            ambiguous = list(safety.get("ambiguous_dates", ambiguous))
            disagreements = duplicate.compare(local["fields"], ai_fields)
            for key, value in ai_fields.items():
                current = fields.get(key)
                if isinstance(value, dict) and value.get("value") in (None, "", []):
                    if isinstance(current, dict) and current.get("value") not in (None, "", []):
                        continue  # keep the local result when the AI found nothing
                fields[key] = value
            _rescore(
                fields,
                ocr_used=document.ocr_used,
                local_doubt_fields=local_doubt,
                disagreements=disagreements,
            )
            ai_used = True
            mode = "local+ai"
        except Exception as exc:
            warnings.append(str(exc))
            mode = "local+ai-fallback"
            if config.EXTRACTION_MODE in ("vision", "ai"):
                warnings.append("AI mode was requested; review the local extraction carefully")

    fingerprint = duplicate.fingerprint(fields)
    prior = db.find_duplicate(fingerprint)
    checks, verdict = validation.validate(
        fields,
        ocr_used=document.ocr_used,
        ambiguous_dates=ambiguous,
        injection_detected=injection,
        handwritten_note_detected=handwritten,
        disagreements=disagreements,
        duplicate=prior,
        local_doubt_fields=local_doubt,
    )
    if warnings:
        rate_limited_only = all(_is_rate_limit(warning) for warning in warnings)
        if rate_limited_only and not verdict["reasons"]:
            # Transient AI rate limit: the local extraction passed every deterministic check.
            # Keep the safe decision and show the warning without forcing an override.
            verdict["warnings"] = warnings
            verdict["reasons"] = []
            verdict["decision"] = "safe_to_approve"
        else:
            verdict["reasons"] = warnings + verdict["reasons"]
            verdict["decision"] = "needs_review"

    return {
        "fields": fields,
        "highlights": document.highlights(fields),
        "page_count": len(document.pages),
        "validation": checks,
        "verdict": verdict,
        "extraction_mode": mode,
        "ai": {
            "provider": config.AI_PROVIDER,
            "model": config.AI_MODEL if ai_used else None,
            "used": ai_used,
            "disagreements": disagreements,
            "skipped_reason": ai_skipped_reason,
        },
        "extraction_warnings": warnings,
        "fingerprint": fingerprint,
        "_meta": {
            "ocr_used": document.ocr_used,
            "ambiguous_dates": ambiguous,
            "injection_detected": injection,
            "handwritten_note_detected": handwritten,
            "disagreements": disagreements,
            "local_doubt_fields": local_doubt,
            "file_path": str(path),
        },
    }


def _rescore(
    fields: dict[str, Any],
    *,
    ocr_used: bool,
    local_doubt_fields: list[str] | None,
    disagreements: list[str] | None,
) -> None:
    """Replace the vision layer's constant certainty with a local evidence signal.

    Certainty only ever goes down from the value supplied by the extractor:
    OCR, a field the local parser doubted, or a disagreement between the two
    extractors lower it. Clerk-verified values (certainty 1.0) are untouched.
    """
    doubt = set(local_doubt_fields or [])
    disagree_keys: set[str] = set()
    for item in disagreements or []:
        key = str(item).split(":", 1)[0].strip()
        if key and key != "line item totals":
            disagree_keys.add(key)
    line_totals_disagree = any(
        str(item).startswith("line item totals") for item in (disagreements or [])
    )

    def penalise(item: dict, key: str | None) -> None:
        if (item.get("certainty") or 0) >= 1.0:
            return
        score = float(item.get("certainty") or 0)
        if ocr_used:
            score = min(score, 0.88)
        if key is not None and key in doubt and score >= config.MIN_CERTAINTY:
            score = min(score, 0.78)
        if key is not None and key in disagree_keys:
            score = min(score, 0.75)
        if key is None and line_totals_disagree:
            score = min(score, 0.80)
        item["certainty"] = round(max(score, 0.0), 2)

    for key, item in fields.items():
        if key == "line_items":
            for line in item or []:
                if isinstance(line, dict):
                    penalise(line, None)
            continue
        if isinstance(item, dict):
            penalise(item, key)


def _refresh_meta_after_edits(extraction: dict[str, Any], edited: set[str]) -> None:
    """Drop extraction-time doubts/ambiguity for fields the clerk has now verified."""
    meta = extraction.setdefault("_meta", {})
    fields = extraction.get("fields") or {}

    edited_dates = {key for key in edited if key in ("invoice_date", "due_date")}
    if edited_dates:
        ambiguous = [key for key in (meta.get("ambiguous_dates") or []) if key not in edited_dates]
        for key in sorted(edited_dates):
            raw = validation.value(fields, key)
            if raw in (None, ""):
                continue
            _iso, is_ambiguous = heuristic._date(str(raw))
            if is_ambiguous and key not in ambiguous:
                ambiguous.append(key)
        meta["ambiguous_dates"] = ambiguous

    if edited:
        doubt = [
            key
            for key in (meta.get("local_doubt_fields") or [])
            if key not in edited and not (key.startswith("line_items[") and "line_items" in edited)
        ]
        meta["local_doubt_fields"] = doubt


def revalidate(extraction: dict[str, Any], exclude_id: str | None = None) -> dict[str, Any]:
    """Recompute fingerprint, duplicate check, validation and verdict after edits."""
    meta = extraction.get("_meta", {})
    fields = extraction["fields"]
    _rescore(
        fields,
        ocr_used=bool(meta.get("ocr_used")),
        local_doubt_fields=meta.get("local_doubt_fields") or [],
        disagreements=meta.get("disagreements") or [],
    )
    extraction["fingerprint"] = duplicate.fingerprint(fields)
    prior = db.find_duplicate(extraction["fingerprint"], exclude_id)
    checks, verdict = validation.validate(
        fields,
        ocr_used=bool(meta.get("ocr_used")),
        ambiguous_dates=list(meta.get("ambiguous_dates") or []),
        injection_detected=bool(meta.get("injection_detected")),
        handwritten_note_detected=bool(meta.get("handwritten_note_detected")),
        disagreements=list(meta.get("disagreements") or []),
        duplicate=prior,
        local_doubt_fields=list(meta.get("local_doubt_fields") or []),
    )
    extraction["validation"] = checks
    extraction["verdict"] = verdict
    file_path = meta.get("file_path")
    if file_path and Path(file_path).exists():
        extraction["highlights"] = documents.refresh_highlights(file_path, fields)
    return extraction


def apply_corrections(extraction: dict[str, Any], patch: dict[str, Any]) -> list[str]:
    """Apply a partial field patch. Returns human-readable change descriptions."""
    changes: list[str] = []
    edited: set[str] = set()
    for key, incoming in (patch or {}).items():
        if key not in extraction["fields"]:
            continue
        current = extraction["fields"][key]
        if key == "line_items":
            if isinstance(incoming, list):
                new_items = []
                for item in incoming:
                    if not isinstance(item, dict):
                        continue
                    new_items.append(
                        {
                            "description": str(item.get("description") or ""),
                            "quantity": _num(item.get("quantity")),
                            "unit_price": _num(item.get("unit_price")),
                            "total": _num(item.get("total")),
                            "certainty": 1.0,  # clerk-verified
                            "evidence": item.get("evidence") or "clerk-corrected",
                            "page": item.get("page") or 1,
                        }
                    )
                if extraction["fields"][key] != new_items:
                    changes.append("line_items updated")
                    edited.add("line_items")
                extraction["fields"][key] = new_items
            continue
        if isinstance(incoming, dict) and "value" in incoming:
            new_value = incoming["value"]
        elif isinstance(incoming, (str, int, float)) or incoming is None:
            new_value = incoming
        else:
            continue
        if isinstance(current, dict) and current.get("value") != new_value:
            changes.append(f"{key}: {current.get('value')!r} -> {new_value!r}")
            edited.add(key)
            current["value"] = new_value
            current["certainty"] = 1.0  # clerk-verified
            current["evidence"] = str(incoming.get("evidence") or "clerk-corrected") if isinstance(incoming, dict) else "clerk-corrected"
    _refresh_meta_after_edits(extraction, edited)
    return changes


def _num(raw: Any) -> float | int | None:
    if raw in (None, ""):
        return None
    try:
        number = float(raw)
    except (ValueError, TypeError):
        return None
    return int(number) if number.is_integer() else round(number, 2)
