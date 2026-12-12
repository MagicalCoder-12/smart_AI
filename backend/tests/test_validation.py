from app.extraction.heuristic import field, parse
from app.extraction.validation import validate


def clean_fields():
    return {
        "vendor": field("Acme Corp Ltd", 0.97, "Supplier: Acme Corp Ltd"),
        "supplier_vat": field("GB123456789", 0.96, "VAT No: GB123456789"),
        "invoice_number": field("INV-1", 0.98, "Invoice No: INV-1"),
        "invoice_date": field("2024-01-15", 0.97, "Invoice Date: 15/01/2024"),
        "due_date": field("2024-02-15", 0.97, "Due Date: 15/02/2024"),
        "po_reference": field("PO-1", 0.9, "PO: PO-1"),
        "currency": field("GBP", 0.98, "£"),
        "subtotal": field(100.0, 0.98, "Subtotal £100.00"),
        "tax": field(20.0, 0.97, "VAT (20%) £20.00"),
        "grand_total": field(120.0, 0.98, "Total Due £120.00"),
        "line_items": [
            {
                "description": "Services", "quantity": 2, "unit_price": 50.0, "total": 100.0,
                "certainty": 0.95, "evidence": "Services 2 £50.00 £100.00", "page": 1,
            }
        ],
    }


def test_clean_invoice_is_safe():
    checks, verdict = validate(clean_fields())
    assert verdict["decision"] == "safe_to_approve", verdict["reasons"]
    assert all(checks[key] for key in (
        "line_items_sum_matches_subtotal", "line_totals_match_qty_x_price",
        "subtotal_plus_tax_equals_total", "dates_valid_and_ordered",
        "required_fields_present", "all_values_have_evidence",
    ))


def test_bad_arithmetic_forces_review():
    fields = clean_fields()
    fields["grand_total"]["value"] = 130.0
    checks, verdict = validate(fields)
    assert checks["subtotal_plus_tax_equals_total"] is False
    assert verdict["decision"] == "needs_review"
    assert any("Subtotal + tax" in reason for reason in verdict["reasons"])


def test_missing_evidence_forces_review():
    fields = clean_fields()
    fields["vendor"]["evidence"] = ""
    _, verdict = validate(fields)
    assert verdict["decision"] == "needs_review"
    assert any("vendor" in reason for reason in verdict["reasons"])


def test_duplicate_and_high_value_force_review():
    _, verdict = validate(
        clean_fields(),
        duplicate={"type": "already_paid_register", "reference": "INV-1"},
    )
    assert verdict["decision"] == "needs_review"
    assert any("duplicate" in reason.lower() for reason in verdict["reasons"])

    fields = clean_fields()
    fields["grand_total"]["value"] = 6000.0
    _, verdict = validate(fields)
    assert any("High-value" in reason for reason in verdict["reasons"])


def test_injection_and_ambiguous_dates_are_flagged():
    fields = clean_fields()
    _, verdict = validate(fields, injection_detected=True, ambiguous_dates=["invoice_date"])
    joined = " ".join(verdict["reasons"]).lower()
    assert "instruction" in joined and "ambiguous" in joined
