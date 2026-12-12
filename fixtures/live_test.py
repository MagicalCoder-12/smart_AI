"""Upload every fixture to the RUNNING API (including live AI when configured) and
compare the response with hand-written ground truth.

Usage: python fixtures/live_test.py
Writes fixtures/results/LIVE_RESULTS.md and live_results.json.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
RESULTS.mkdir(exist_ok=True)
BASE = os.getenv("LIVE_API_URL", "http://127.0.0.1:8000").rstrip("/")
DELAY = float(os.getenv("LIVE_UPLOAD_DELAY", "2"))  # seconds between uploads (rate limits)

ITEMS_KEYS = ("description", "quantity", "unit_price", "total")


def close(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(float(a) - float(b)) <= 0.01
    return str(a or "").strip() == str(b or "").strip()


def compare(path: Path, truth: dict, response: dict) -> dict:
    extraction = response["extraction"]
    fields = extraction["fields"]
    validation = extraction["validation"]
    wrong: list[str] = []
    checked = 0

    for key, expected in truth["fields"].items():
        if expected is None:
            continue
        checked += 1
        actual = fields.get(key, {}).get("value")
        if not close(expected, actual):
            wrong.append(f"{key}: expected {expected!r}, got {actual!r}")

    actual_items = fields.get("line_items") or []
    for index, expected in enumerate(truth["line_items"]):
        checked += 4
        actual = actual_items[index] if index < len(actual_items) else {}
        for key in ITEMS_KEYS:
            if not close(expected[key], actual.get(key)):
                wrong.append(f"line_items[{index}].{key}: expected {expected[key]!r}, got {actual.get(key)!r}")
    if len(actual_items) > len(truth["line_items"]):
        wrong.append(f"extra line items: {len(actual_items) - len(truth['line_items'])}")

    flags = truth["expected_flags"]
    actual_flags = {
        "ambiguous_dates": validation.get("ambiguous_dates") or [],
        "injection": bool(validation.get("injection_text_detected")),
        "handwritten": bool(validation.get("handwritten_note_detected")),
        "duplicate": validation.get("duplicate") is not None,
    }
    flag_wrong = []
    for key, expected in flags.items():
        actual = actual_flags.get(key)
        same = set(expected) == set(actual) if isinstance(expected, list) else expected == actual
        if not same:
            flag_wrong.append(f"{key}: expected {expected!r}, got {actual!r}")
    checked += len(flags)

    decision = extraction["verdict"]["decision"]
    false_approval = decision == "safe_to_approve" and (
        bool(wrong) or truth["expected_verdict"] == "needs_review"
    )
    return {
        "filename": path.name,
        "checked": checked,
        "wrong": wrong,
        "flag_wrong": flag_wrong,
        "expected_verdict": truth["expected_verdict"],
        "actual_verdict": decision,
        "verdict_ok": decision == truth["expected_verdict"],
        "false_approval": false_approval,
        "reasons": extraction["verdict"]["reasons"],
        "mode": extraction["extraction_mode"],
        "ai_used": extraction.get("ai", {}).get("used"),
        "ai_model": extraction.get("ai", {}).get("model"),
        "ai_disagreements": extraction.get("ai", {}).get("disagreements", []),
        "warnings": extraction.get("extraction_warnings", []),
    }


def main() -> None:
    health = httpx.get(f"{BASE}/api/health", timeout=10).json()
    print(f"API {BASE}: ai_configured={health.get('vision_enabled')} model={health.get('ai_model')} ocr={health.get('ocr_available')}")

    rows = []
    with httpx.Client(timeout=240) as client:
        for path in sorted((HERE / "invoices").glob("*.pdf")):
            truth_path = HERE / "ground_truth" / f"{path.stem}.json"
            if not truth_path.exists():
                continue
            truth = json.loads(truth_path.read_text(encoding="utf-8"))
            with path.open("rb") as handle:
                response = client.post(
                    f"{BASE}/api/invoices/upload",
                    files={"file": (path.name, handle, "application/pdf")},
                    data={"clerk": "live-verification"},
                )
            if response.status_code != 201:
                rows.append({
                    "filename": path.name, "checked": 0,
                    "wrong": [f"UPLOAD FAILED HTTP {response.status_code}: {response.text[:200]}"],
                    "flag_wrong": [], "expected_verdict": truth["expected_verdict"],
                    "actual_verdict": "ERROR", "verdict_ok": False, "false_approval": False,
                    "reasons": [], "mode": "-", "ai_used": None, "ai_model": None,
                    "ai_disagreements": [], "warnings": [],
                })
                continue
            rows.append(compare(path, truth, response.json()))
            if DELAY:
                time.sleep(DELAY)

    (RESULTS / "live_results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [
        "# Live API verification (through the running server)",
        "",
        f"API: `{BASE}` · AI configured: `{health.get('vision_enabled')}` · model: `{health.get('ai_model')}` · OCR: `{health.get('ocr_available')}`",
        "",
        "| Invoice | Checks | Wrong values / flags | Verdict | Expected | Correct? | False approval? | AI |",
        "|---|---:|---|---|---|---|---|---|",
    ]
    for row in rows:
        problems = "; ".join(row["wrong"] + row["flag_wrong"]) or "none"
        lines.append(
            f"| {row['filename']} | {row['checked']} | {problems} | {row['actual_verdict']} | "
            f"{row['expected_verdict']} | {'yes' if row['verdict_ok'] else 'NO'} | "
            f"{'YES' if row['false_approval'] else 'no'} | {'used' if row['ai_used'] else 'not used'} |"
        )
    lines.append("")
    lines.append("## Reasons / warnings observed")
    for row in rows:
        lines.append(f"### {row['filename']}")
        lines.extend(f"- {reason}" for reason in (row["reasons"] + row["warnings"])) or ["- (none)"]
        if row["ai_disagreements"]:
            lines.append("- AI/local disagreements: " + "; ".join(row["ai_disagreements"]))
        lines.append("")
    (RESULTS / "LIVE_RESULTS.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
