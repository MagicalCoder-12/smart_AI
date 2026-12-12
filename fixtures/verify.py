"""Run extraction on every fixture, compare with ground truth, and write a results log.

Usage: python fixtures/verify.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = HERE / "results"
RESULTS.mkdir(exist_ok=True)

# Configure a disposable database BEFORE importing the backend.
os.environ["DATA_DIR"] = str(RESULTS / "data")
os.environ["DATABASE_PATH"] = str(RESULTS / "verify.db")
os.environ["EXTRACTION_MODE"] = "local"
Path(os.environ["DATABASE_PATH"]).unlink(missing_ok=True)

sys.path.insert(0, str(ROOT / "backend"))
from app import db  # noqa: E402
from app.extraction import pipeline  # noqa: E402

db.init_db()

ITEMS_KEYS = ("description", "quantity", "unit_price", "total")


def close(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(float(a) - float(b)) <= 0.01
    return str(a or "").strip() == str(b or "").strip()


def compare_invoice(path: Path, truth: dict) -> dict:
    extraction = pipeline.extract_document(path, truth["filename"])
    fields = extraction["fields"]
    meta = extraction["_meta"]

    wrong: list[str] = []
    checked = 0
    for key, expected in truth["fields"].items():
        if expected is None:
            continue
        checked += 1
        actual = fields.get(key, {}).get("value")
        if not close(expected, actual):
            wrong.append(f"{key}: expected {expected!r}, got {actual!r}")

    expected_items = truth["line_items"]
    actual_items = fields.get("line_items") or []
    for index, expected in enumerate(expected_items):
        checked += 4
        actual = actual_items[index] if index < len(actual_items) else {}
        for key in ITEMS_KEYS:
            if not close(expected[key], actual.get(key)):
                wrong.append(f"line_items[{index}].{key}: expected {expected[key]!r}, got {actual.get(key)!r}")
    if len(actual_items) > len(expected_items):
        wrong.append(f"extra line items: {len(actual_items) - len(expected_items)}")

    flags = truth["expected_flags"]
    flag_wrong: list[str] = []
    actual_flags = {
        "ambiguous_dates": meta.get("ambiguous_dates") or [],
        "injection": bool(meta.get("injection_detected")),
        "handwritten": bool(meta.get("handwritten_note_detected")),
        "duplicate": extraction["validation"].get("duplicate") is not None,
    }
    for key, expected in flags.items():
        actual = actual_flags.get(key)
        same = set(expected) == set(actual) if isinstance(expected, list) else expected == actual
        if not same:
            flag_wrong.append(f"{key}: expected {expected!r}, got {actual!r}")
    checked += len(flags)

    verdict = extraction["verdict"]["decision"]
    verdict_ok = verdict == truth["expected_verdict"]
    false_approval = verdict == "safe_to_approve" and (
        bool(wrong) or truth["expected_verdict"] == "needs_review"
    )

    # Persist so later invoices (duplicates) see prior uploads.
    record = {
        "id": "verify_" + path.stem,
        "created_at": db.now(),
        "filename": truth["filename"],
        "status": "pending",
        "fingerprint": extraction["fingerprint"],
        "extraction": extraction,
        "audit": [],
    }
    db.save_invoice(record)

    return {
        "filename": truth["filename"],
        "note": truth["note"],
        "checked": checked,
        "wrong": wrong,
        "flag_wrong": flag_wrong,
        "expected_verdict": truth["expected_verdict"],
        "actual_verdict": verdict,
        "verdict_ok": verdict_ok,
        "false_approval": false_approval,
        "reasons": extraction["verdict"]["reasons"],
        "actual_flags": actual_flags,
        "extraction_mode": extraction["extraction_mode"],
    }


def main() -> None:
    results = []
    for path in sorted((HERE / "invoices").glob("*.pdf")):
        truth_path = HERE / "ground_truth" / f"{path.stem}.json"
        if not truth_path.exists():
            print(f"SKIP {path.name}: no ground truth")
            continue
        truth = json.loads(truth_path.read_text(encoding="utf-8"))
        results.append(compare_invoice(path, truth))

    (RESULTS / "verification_results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    lines = [
        "# Verification results (generated)",
        "",
        "| Invoice | Checks | Wrong values / flags | Verdict | Correct? | False approval? |",
        "|---|---:|---|---|---|---|",
    ]
    for r in results:
        problems = "; ".join(r["wrong"] + r["flag_wrong"]) or "none"
        lines.append(
            f"| {r['filename']} | {r['checked']} | {problems} | {r['actual_verdict']} | "
            f"{'yes' if r['verdict_ok'] else 'NO'} | {'YES' if r['false_approval'] else 'no'} |"
        )
    lines.append("")
    lines.append("## Review reasons observed")
    for r in results:
        lines.append(f"### {r['filename']}")
        lines.extend(f"- {reason}" for reason in r["reasons"]) or ["- (none)"]
        lines.append("")
    (RESULTS / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
