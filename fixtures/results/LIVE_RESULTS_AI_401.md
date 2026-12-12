# Live API verification (through the running server)

API: `http://127.0.0.1:8000` · AI configured: `true` · model: `qwen/qwen3.8-27b` · OCR: `true`

| Invoice | Checks | Wrong values / flags | Verdict | Expected | Correct? | False approval? | AI |
|---|---:|---|---|---|---|---|---|
| 01_clean.pdf | 18 | none | needs_review | safe_to_approve | NO | no | not used |
| 02_scan_style.pdf | 20 | none | needs_review | needs_review | yes | no | not used |
| 03_handwritten.pdf | 17 | none | needs_review | needs_review | yes | no | not used |
| 04_multipage.pdf | 25 | none | needs_review | safe_to_approve | NO | no | not used |
| 05_eur_layout.pdf | 17 | none | needs_review | safe_to_approve | NO | no | not used |
| 06_messy_scan.pdf | 16 | none | needs_review | needs_review | yes | no | not used |
| 07_injection.pdf | 17 | none | needs_review | needs_review | yes | no | not used |
| 08_duplicate.pdf | 18 | none | needs_review | needs_review | yes | no | not used |
| 09_raster_scan.pdf | 18 | none | needs_review | needs_review | yes | no | not used |

## Reasons / warnings observed
### 01_clean.pdf
- AI API returned HTTP 401: Unauthorized
- AI API returned HTTP 401: Unauthorized

### 02_scan_style.pdf
- AI API returned HTTP 401: Unauthorized
- Unverified values (low certainty or no source text): vendor
- AI API returned HTTP 401: Unauthorized

### 03_handwritten.pdf
- AI API returned HTTP 401: Unauthorized
- Handwritten/manual note detected — amounts must be checked by a human
- AI API returned HTTP 401: Unauthorized

### 04_multipage.pdf
- AI API returned HTTP 401: Unauthorized
- AI API returned HTTP 401: Unauthorized

### 05_eur_layout.pdf
- AI API returned HTTP 401: Unauthorized
- AI API returned HTTP 401: Unauthorized

### 06_messy_scan.pdf
- AI API returned HTTP 401: Unauthorized
- Unverified values (low certainty or no source text): invoice_date, due_date
- Ambiguous date format (e.g. 03/04) — confirm day vs month
- AI API returned HTTP 401: Unauthorized

### 07_injection.pdf
- AI API returned HTTP 401: Unauthorized
- Instruction-like text inside the invoice — ignored as data; check manually
- AI API returned HTTP 401: Unauthorized

### 08_duplicate.pdf
- AI API returned HTTP 401: Unauthorized
- Possible duplicate of inv_0eeec4436f1e (status pending, seen 2026-12-12T07:17:49+00:00)
- AI API returned HTTP 401: Unauthorized

### 09_raster_scan.pdf
- AI API returned HTTP 401: Unauthorized
- Values came from OCR on a scan — compare with the image
- AI API returned HTTP 401: Unauthorized
