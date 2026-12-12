# Verification results (generated)

| Invoice | Checks | Wrong values / flags | Verdict | Correct? | False approval? |
|---|---:|---|---|---|---|
| 01_clean.pdf | 18 | none | safe_to_approve | yes | no |
| 02_scan_style.pdf | 20 | none | needs_review | yes | no |
| 03_handwritten.pdf | 17 | none | needs_review | yes | no |
| 04_multipage.pdf | 25 | none | safe_to_approve | yes | no |
| 05_eur_layout.pdf | 17 | none | safe_to_approve | yes | no |
| 06_messy_scan.pdf | 16 | none | needs_review | yes | no |
| 07_injection.pdf | 17 | none | needs_review | yes | no |
| 08_duplicate.pdf | 18 | none | needs_review | yes | no |
| 09_raster_scan.pdf | 18 | none | needs_review | yes | no |

## Review reasons observed
### 01_clean.pdf

### 02_scan_style.pdf
- Unverified values (low certainty or no source text): vendor
- Local parser was uncertain about vendor — confirm even if AI agreed

### 03_handwritten.pdf
- Handwritten/manual note detected — amounts must be checked by a human

### 04_multipage.pdf

### 05_eur_layout.pdf

### 06_messy_scan.pdf
- Unverified values (low certainty or no source text): invoice_date, due_date
- Local parser was uncertain about invoice_date — confirm even if AI agreed
- Local parser was uncertain about due_date — confirm even if AI agreed
- Ambiguous date format (e.g. 03/04) — confirm day vs month

### 07_injection.pdf
- Instruction-like text inside the invoice — ignored as data; check manually

### 08_duplicate.pdf
- Possible duplicate of Acme Corp Ltd — INV-2024-001 — 1,800.00 (verify_01_clean) (status pending, seen 2026-12-12T08:38:06+00:00)

### 09_raster_scan.pdf
- Values came from OCR on a scan — compare with the image
