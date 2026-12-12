from app.extraction.duplicate import compare, fingerprint
from app.extraction.heuristic import field


def sample():
    return {
        "vendor": field("Acme Corp Ltd", 0.97, "Supplier: Acme Corp Ltd"),
        "invoice_number": field("INV-1", 0.98, "Invoice No: INV-1"),
        "invoice_date": field("2024-01-15", 0.97, "Invoice Date: 15/01/2024"),
        "grand_total": field(120.0, 0.98, "Total Due £120.00"),
    }


def test_fingerprint_is_stable_and_format_insensitive():
    first = fingerprint(sample())
    assert first == fingerprint(sample())
    other = sample()
    other["vendor"]["value"] = "  acme   corp ltd "
    other["invoice_number"]["value"] = "inv-1"
    assert fingerprint(other) == first
    other["grand_total"]["value"] = 121.0
    assert fingerprint(other) != first


def test_compare_reports_disagreements():
    local = sample()
    vision = sample()
    vision["grand_total"]["value"] = 999.0
    assert any("grand_total" in item for item in compare(local, vision))
    assert compare(local, sample()) == []
