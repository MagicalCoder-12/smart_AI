"""SQLite persistence: invoices, audit events and the duplicate-payment register."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoices (
    id              TEXT PRIMARY KEY,
    created_at      TEXT NOT NULL,
    filename        TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending',
    fingerprint     TEXT NOT NULL,
    extraction_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_invoices_fingerprint ON invoices(fingerprint);

CREATE TABLE IF NOT EXISTS events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id TEXT NOT NULL,
    ts         TEXT NOT NULL,
    actor      TEXT NOT NULL,
    action     TEXT NOT NULL,
    details    TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_events_invoice ON events(invoice_id);

CREATE TABLE IF NOT EXISTS known_paid (
    fingerprint    TEXT PRIMARY KEY,
    vendor         TEXT NOT NULL,
    invoice_number TEXT NOT NULL,
    total          REAL NOT NULL,
    invoice_date   TEXT NOT NULL,
    added_at       TEXT NOT NULL,
    source         TEXT NOT NULL DEFAULT ''
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DATABASE_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def save_invoice(record: dict[str, Any]) -> None:
    with connect() as conn:
        conn.execute(
            """INSERT INTO invoices (id, created_at, filename, status, fingerprint, extraction_json)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 status=excluded.status, fingerprint=excluded.fingerprint,
                 extraction_json=excluded.extraction_json""",
            (
                record["id"],
                record["created_at"],
                record["filename"],
                record["status"],
                record["fingerprint"],
                json.dumps(record["extraction"], ensure_ascii=False),
            ),
        )


def get_invoice(invoice_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "filename": row["filename"],
        "status": row["status"],
        "fingerprint": row["fingerprint"],
        "extraction": json.loads(row["extraction_json"]),
        "audit": get_events(row["id"]),
    }


def list_invoices() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, created_at, filename, status, extraction_json FROM invoices ORDER BY created_at DESC"
        ).fetchall()
    out = []
    for row in rows:
        extraction = json.loads(row["extraction_json"])
        fields = extraction.get("fields", {})
        out.append(
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "filename": row["filename"],
                "status": row["status"],
                "verdict": extraction.get("verdict", {}).get("decision"),
                "vendor": _value(fields.get("vendor")),
                "invoice_number": _value(fields.get("invoice_number")),
                "grand_total": _value(fields.get("grand_total")),
                "currency": _value(fields.get("currency")),
            }
        )
    return out


def _value(field: Any) -> Any:
    if isinstance(field, dict):
        return field.get("value")
    return None


def add_event(invoice_id: str, actor: str, action: str, details: str = "") -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO events (invoice_id, ts, actor, action, details) VALUES (?, ?, ?, ?, ?)",
            (invoice_id, now(), actor or "unknown", action, details or ""),
        )


def get_events(invoice_id: str) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT ts, actor, action, details FROM events WHERE invoice_id = ? ORDER BY id",
            (invoice_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def find_duplicate(fingerprint: str, exclude_id: str | None = None) -> dict[str, Any] | None:
    with connect() as conn:
        prior = conn.execute(
            "SELECT id, created_at, status FROM invoices WHERE fingerprint = ? AND id != ? ORDER BY created_at LIMIT 1",
            (fingerprint, exclude_id or ""),
        ).fetchone()
        paid = conn.execute(
            "SELECT invoice_number, vendor, total, invoice_date, added_at, source FROM known_paid WHERE fingerprint = ?",
            (fingerprint,),
        ).fetchone()
    if paid:
        row = conn.execute(
            "SELECT id FROM invoices WHERE fingerprint = ? ORDER BY created_at DESC LIMIT 1",
            (fingerprint,),
        ).fetchone()
        return {
            "type": "already_paid_register",
            "reference": paid["invoice_number"],
            "id": row["id"] if row else None,
            "vendor": paid["vendor"],
            "invoice_number": paid["invoice_number"],
            "invoice_date": paid["invoice_date"],
            "total": paid["total"],
            "status": "paid",
            "seen_at": paid["added_at"],
            "source": paid["source"],
        }
    if prior:
        row = conn.execute(
            "SELECT extraction_json FROM invoices WHERE id = ?", (prior["id"],)
        ).fetchone()
        details: dict[str, Any] = {}
        if row:
            try:
                prior_fields = json.loads(row["extraction_json"]).get("fields") or {}
                details = {
                    "vendor": (prior_fields.get("vendor") or {}).get("value"),
                    "invoice_number": (prior_fields.get("invoice_number") or {}).get("value"),
                    "total": (prior_fields.get("grand_total") or {}).get("value"),
                }
            except (ValueError, TypeError, AttributeError):
                details = {}
        return {
            "type": "previously_uploaded",
            "reference": prior["id"],
            "id": prior["id"],
            "status": prior["status"],
            "seen_at": prior["created_at"],
            **details,
        }
    return None


def add_known_paid(entry: dict[str, Any]) -> None:
    with connect() as conn:
        conn.execute(
            """INSERT INTO known_paid (fingerprint, vendor, invoice_number, total, invoice_date, added_at, source)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(fingerprint) DO UPDATE SET added_at=excluded.added_at, source=excluded.source""",
            (
                entry["fingerprint"],
                entry["vendor"],
                entry["invoice_number"],
                entry["total"],
                entry["invoice_date"],
                now(),
                entry.get("source", ""),
            ),
        )
