# Live API verification (through the running server)

API: `http://127.0.0.1:8000` · AI configured: `true` · model: `qwen/qwen3.8-27b` · OCR: `true`

| Invoice | Checks | Wrong values / flags | Verdict | Expected | Correct? | False approval? | AI |
|---|---:|---|---|---|---|---|---|
| 01_clean.pdf | 18 | none | safe_to_approve | safe_to_approve | yes | no | used |
| 02_scan_style.pdf | 20 | none | needs_review | needs_review | yes | no | used |
| 03_handwritten.pdf | 17 | none | needs_review | needs_review | yes | no | used |
| 04_multipage.pdf | 25 | none | safe_to_approve | safe_to_approve | yes | no | used |
| 05_eur_layout.pdf | 17 | none | safe_to_approve | safe_to_approve | yes | no | used |
| 06_messy_scan.pdf | 16 | none | needs_review | needs_review | yes | no | used |
| 07_injection.pdf | 17 | none | needs_review | needs_review | yes | no | used |
| 08_duplicate.pdf | 18 | none | needs_review | needs_review | yes | no | used |
| 09_raster_scan.pdf | 18 | none | needs_review | needs_review | yes | no | used |

## Reasons / warnings observed
### 01_clean.pdf

### 02_scan_style.pdf
- Local parser was uncertain about vendor — confirm even if AI agreed

### 03_handwritten.pdf
- Handwritten/manual note detected — amounts must be checked by a human

### 04_multipage.pdf

### 05_eur_layout.pdf

### 06_messy_scan.pdf
- Local parser was uncertain about invoice_date — confirm even if AI agreed
- Local parser was uncertain about due_date — confirm even if AI agreed
- Ambiguous date format (e.g. 03/04) — confirm day vs month

### 07_injection.pdf
- Instruction-like text inside the invoice — ignored as data; check manually

### 08_duplicate.pdf
- Possible duplicate of inv_64a336c5df2e (status pending, seen 2026-12-12T07:33:43+00:00)

### 09_raster_scan.pdf
- Values came from OCR on a scan — compare with the image
