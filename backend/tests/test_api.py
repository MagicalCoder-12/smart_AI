from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.extraction.duplicate import fingerprint
from app.main import app

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "invoices"
client = TestClient(app)


def upload(name: str, clerk="test.clerk"):
    with (FIXTURES / name).open("rb") as handle:
        return client.post("/api/invoices/upload", files={"file": (name, handle, "application/pdf")}, data={"clerk": clerk})


def test_upload_extract_get_and_export():
    response = upload("01_clean.pdf")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["extraction"]["verdict"]["decision"] == "safe_to_approve"
    assert body["extraction"]["fields"]["grand_total"]["value"] == 1800.0
    assert body["audit"][0]["actor"] == "test.clerk"

    fetched = client.get(f"/api/invoices/{body['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == body["id"]

    exported = client.get(f"/api/invoices/{body['id']}/export?format=csv")
    assert exported.status_code == 200
    assert "grand_total" in exported.text

    page = client.get(f"/api/invoices/{body['id']}/pages/1")
    assert page.status_code == 200
    assert page.headers["content-type"] == "image/png"


def test_review_and_approval_flow():
    body = upload("01_clean.pdf").json()
    invoice_id = body["id"]

    patched = client.post(
        f"/api/invoices/{invoice_id}/review",
        json={"actor": "test.clerk", "note": "checked vendor", "fields": {"vendor": {"value": "Acme Corp PLC"}}},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["extraction"]["fields"]["vendor"]["value"] == "Acme Corp PLC"
    assert patched.json()["status"] == "corrections_saved"

    approved = client.post(
        f"/api/invoices/{invoice_id}/approve",
        json={"actor": "manager", "note": "verified"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert any(event["action"] == "approved" for event in approved.json()["audit"])

    blocked = client.post(
        f"/api/invoices/{invoice_id}/review",
        json={"actor": "test.clerk", "fields": {"vendor": {"value": "Other"}}},
    )
    assert blocked.status_code == 409


def test_duplicate_upload_is_flagged_and_approval_needs_override():
    first = upload("01_clean.pdf").json()
    second = upload("08_duplicate.pdf").json()
    assert second["extraction"]["validation"]["duplicate"] is not None
    assert second["extraction"]["verdict"]["decision"] == "needs_review"

    blocked = client.post(f"/api/invoices/{second['id']}/approve", json={"actor": "test.clerk"})
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["reasons"]

    approved = client.post(
        f"/api/invoices/{second['id']}/approve",
        json={"actor": "manager", "note": "Original was voided; not paid", "force": True},
    )
    assert approved.status_code == 200, approved.text
    assert any(event["action"] == "approved_with_override" for event in approved.json()["audit"])


def test_paid_register_seeding_flags_duplicate():
    client.post(
        "/api/known-paid",
        json={
            "vendor": "Bellweather Facilities Ltd",
            "invoice_number": "INV-REGISTER-1",
            "total": 500.0,
            "invoice_date": "2024-01-01",
        },
    )
    # Build a document whose values match the seeded register entry.
    import tempfile
    from app.extraction import pipeline

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "register.pdf"
        from reportlab.pdfgen import canvas

        c = canvas.Canvas(str(path))
        c.drawString(50, 780, "Supplier: Bellweather Facilities Ltd")
        c.drawString(50, 760, "Invoice No: INV-REGISTER-1")
        c.drawString(50, 740, "Invoice Date: 01/01/2024")
        c.drawString(50, 720, "Due Date: 01/02/2024")
        c.drawString(50, 700, "Description Qty Unit Price Total")
        c.drawString(50, 680, "Service 1 £500.00 £500.00")
        c.drawString(50, 660, "Subtotal £500.00")
        c.drawString(50, 640, "VAT (20%) £0.00")
        c.drawString(50, 620, "Total Due £500.00")
        c.save()
        extraction = pipeline.extract_document(path, "register.pdf")
        assert extraction["validation"]["duplicate"]["type"] == "already_paid_register"


def test_unsupported_file_is_rejected():
    response = client.post("/api/invoices/upload", files={"file": ("bad.txt", b"hello", "text/plain")})
    assert response.status_code == 415
