"""Invoice Reader API."""
from __future__ import annotations

import csv
import io
import time
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import config, db
from .extraction import documents, duplicate, pipeline
from .models import ApproveRequest, KnownPaidRequest, ReviewRequest

app = FastAPI(
    title="Invoice Reader",
    version="2.0",
    description="Evidence-first invoice extraction with duplicate detection and a clerk review workflow.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
db.init_db()

_rate_window: dict[str, list[float]] = defaultdict(list)


def _public(extraction: dict[str, Any]) -> dict[str, Any]:
    """Hide internal metadata from API responses."""
    return {key: value for key, value in extraction.items() if not key.startswith("_")}


def _envelope(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": record["id"],
        "created_at": record["created_at"],
        "filename": record["filename"],
        "status": record["status"],
        "extraction": _public(record["extraction"]),
        "audit": record["audit"],
    }


def _check_rate(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    hits = [stamp for stamp in _rate_window[ip] if now - stamp < 60]
    if len(hits) >= config.UPLOAD_RATE_LIMIT:
        raise HTTPException(429, "Too many uploads from this address; try again shortly")
    hits.append(now)
    _rate_window[ip] = hits


def _field_bundle(record: dict[str, Any]) -> dict[str, Any]:
    fields = record["extraction"]["fields"]
    return {
        "vendor": fields.get("vendor", {}),
        "invoice_number": fields.get("invoice_number", {}),
        "invoice_date": fields.get("invoice_date", {}),
        "grand_total": fields.get("grand_total", {}),
    }


@app.get("/health")
@app.get("/api/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "extraction_mode": config.EXTRACTION_MODE,
        "vision_enabled": str(bool(config.AI_API_KEY)).lower(),
        "ai_provider": config.AI_PROVIDER,
        "ai_model": config.AI_MODEL,
        "ocr_available": str(documents.ocr_available()).lower(),
    }


@app.get("/api/config")
def public_config() -> dict[str, Any]:
    return {
        "high_value_threshold": config.HIGH_VALUE_THRESHOLD,
        "min_certainty": config.MIN_CERTAINTY,
        "max_upload_bytes": config.MAX_UPLOAD_BYTES,
        "extraction_mode": config.EXTRACTION_MODE,
        "ai_provider": config.AI_PROVIDER,
        "ai_model": config.AI_MODEL,
        "ai_configured": bool(config.AI_API_KEY),
        "ai_only_when_uncertain": config.AI_ONLY_WHEN_UNCERTAIN,
        "ocr_available": documents.ocr_available(),
    }


@app.post("/api/invoices/upload", status_code=201)
async def upload(request: Request, file: UploadFile = File(...), clerk: str = Form("clerk")) -> dict[str, Any]:
    _check_rate(request)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in config.ALLOWED_EXTENSIONS:
        raise HTTPException(415, f"Unsupported file type '{suffix}'. Use PDF, PNG, JPG, TIFF, BMP or WEBP")
    content = await file.read()
    if not content:
        raise HTTPException(422, "Empty file")
    if len(content) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"File exceeds the {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit")

    invoice_id = "inv_" + uuid.uuid4().hex[:12]
    path = config.UPLOAD_DIR / f"{invoice_id}{suffix}"
    path.write_bytes(content)

    try:
        extraction = pipeline.extract_document(path, file.filename or "invoice")
    except Exception as exc:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass  # never mask the original extraction error with a cleanup failure
        raise HTTPException(422, f"Could not read this document: {exc}") from exc

    record = {
        "id": invoice_id,
        "created_at": db.now(),
        "filename": file.filename or "invoice",
        "status": "pending",
        "fingerprint": extraction["fingerprint"],
        "extraction": extraction,
        "audit": [],
    }
    db.add_event(
        invoice_id,
        clerk,
        "uploaded",
        f"{file.filename} — {extraction['verdict']['decision']}",
    )
    record["audit"] = db.get_events(invoice_id)
    db.save_invoice(record)
    return _envelope(record)


@app.get("/api/invoices")
def list_invoices() -> list[dict[str, Any]]:
    return db.list_invoices()


@app.get("/api/invoices/{invoice_id}")
def get_invoice(invoice_id: str) -> dict[str, Any]:
    record = db.get_invoice(invoice_id)
    if not record:
        raise HTTPException(404, "Invoice not found")
    return _envelope(record)


@app.get("/api/invoices/{invoice_id}/pages/{number}")
def page_image(invoice_id: str, number: int) -> Response:
    record = db.get_invoice(invoice_id)
    if not record:
        raise HTTPException(404, "Invoice not found")
    path = Path(record["extraction"]["_meta"]["file_path"])
    if not path.exists():
        raise HTTPException(404, "Source document no longer available")
    try:
        document = documents.load_document(path)
    except Exception as exc:
        raise HTTPException(422, f"Could not render page: {exc}") from exc
    image = document.render_page(number)
    if image is None:
        raise HTTPException(404, f"Page {number} not found")
    return Response(content=image, media_type="image/png", headers={"Cache-Control": "max-age=3600"})


@app.post("/api/invoices/{invoice_id}/review")
def review(invoice_id: str, body: ReviewRequest) -> dict[str, Any]:
    record = db.get_invoice(invoice_id)
    if not record:
        raise HTTPException(404, "Invoice not found")
    if record["status"] == "approved":
        raise HTTPException(409, "An approved invoice cannot be edited")
    changes = pipeline.apply_corrections(record["extraction"], body.fields)
    pipeline.revalidate(record["extraction"], exclude_id=invoice_id)
    record["status"] = "corrections_saved" if changes else record["status"]
    record["fingerprint"] = record["extraction"]["fingerprint"]
    db.add_event(invoice_id, body.actor, "corrections_saved", body.note or "; ".join(changes) or "no changes")
    record["audit"] = db.get_events(invoice_id)
    db.save_invoice(record)
    return _envelope(record)


@app.post("/api/invoices/{invoice_id}/approve")
def approve(invoice_id: str, body: ApproveRequest) -> dict[str, Any]:
    record = db.get_invoice(invoice_id)
    if not record:
        raise HTTPException(404, "Invoice not found")
    if record["status"] == "approved":
        raise HTTPException(409, "Invoice already approved")

    changes = pipeline.apply_corrections(record["extraction"], body.fields)
    pipeline.revalidate(record["extraction"], exclude_id=invoice_id)
    record["fingerprint"] = record["extraction"]["fingerprint"]
    if changes:
        record["status"] = "corrections_saved"
        db.add_event(invoice_id, body.actor, "corrections_saved", "; ".join(changes))
        db.save_invoice(record)

    decision = record["extraction"]["verdict"]["decision"]
    if decision == "needs_review" and not body.force:
        detail = {
            "message": "Approval blocked: this invoice needs review",
            "reasons": record["extraction"]["verdict"]["reasons"],
        }
        raise HTTPException(status_code=409, detail=detail)
    if decision == "needs_review" and body.force and not body.note.strip():
        raise HTTPException(422, "An override reason is required when approving a flagged invoice")

    record["status"] = "approved"
    fields = _field_bundle(record)
    db.add_known_paid(
        {
            "fingerprint": record["fingerprint"],
            "vendor": str(fields["vendor"].get("value") or ""),
            "invoice_number": str(fields["invoice_number"].get("value") or ""),
            "total": float(fields["grand_total"].get("value") or 0),
            "invoice_date": str(fields["invoice_date"].get("value") or ""),
            "source": f"approved {invoice_id}",
        }
    )
    db.add_event(
        invoice_id,
        body.actor,
        "approved_with_override" if decision == "needs_review" else "approved",
        body.note.strip() or "No override; all checks passed",
    )
    record["audit"] = db.get_events(invoice_id)
    db.save_invoice(record)
    return _envelope(record)


@app.get("/api/invoices/{invoice_id}/export")
def export(invoice_id: str, format: str = Query("json", pattern="^(json|csv)$")) -> Response:
    record = db.get_invoice(invoice_id)
    if not record:
        raise HTTPException(404, "Invoice not found")
    payload = _public(record["extraction"])
    if format == "json":
        return Response(
            content=__import__("json").dumps(payload, indent=2, ensure_ascii=False),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{invoice_id}.json"'},
        )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["field", "value", "certainty", "evidence", "page"])
    for key, item in payload["fields"].items():
        if key == "line_items":
            continue
        writer.writerow([key, item.get("value"), item.get("certainty"), item.get("evidence"), item.get("page")])
    for index, item in enumerate(payload["fields"].get("line_items") or [], start=1):
        writer.writerow(
            [
                f"line_item_{index}",
                f"{item.get('description')} | {item.get('quantity')} | {item.get('unit_price')} | {item.get('total')}",
                item.get("certainty"),
                item.get("evidence"),
                item.get("page"),
            ]
        )
    writer.writerow(["verdict", payload["verdict"]["decision"], "", "; ".join(payload["verdict"]["reasons"]), ""])
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{invoice_id}.csv"'},
    )


@app.post("/api/known-paid", status_code=201)
def seed_known_paid(body: KnownPaidRequest) -> dict[str, Any]:
    fields = {
        "vendor": {"value": body.vendor},
        "invoice_number": {"value": body.invoice_number},
        "invoice_date": {"value": body.invoice_date},
        "grand_total": {"value": body.total},
    }
    entry = body.model_dump()
    entry["fingerprint"] = duplicate.fingerprint(fields)
    db.add_known_paid(entry)
    return entry


# Serve the built frontend when present (single-container deployment).
_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _DIST.exists():
    app.mount("/", StaticFiles(directory=str(_DIST), html=True), name="frontend")
