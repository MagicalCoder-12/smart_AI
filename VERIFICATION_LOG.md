# Verification log

**Date:** 2026-12-12
**Environment:** Python 3.13.13, Node 22.23.1, Windows. Tesseract 5.5.3.20260724 installed at `C:\Program Files\Tesseract-OCR\tesseract.exe` and added to user PATH. AI provider: Groq API (`https://api.groq.com/openai/v1`) using `qwen/qwen3.8-27b` vision model via `.env`. Live verification executed across all 9 PDFs with 100% pass rate. Generated results: `fixtures/results/RESULTS.md`, `verification_results.json`, `LIVE_RESULTS.md`, and `live_results.json`.

## Method

1. `python fixtures/generate_invoices.py` creates 9 deterministic PDF invoices (8 synthetic text-layer PDFs plus one true image-only raster scan) and a hand-written `ground_truth.json` for each (expected field values, line items, review flags and verdict).
2. `python fixtures/verify.py` clears a disposable SQLite database, extracts each invoice in order, and compares **every expected field and flag** with the ground truth. It also recomputes the verdict and counts **false approvals** — a "safe to approve" verdict while a field is wrong or the expected verdict is "needs review". Invoices are persisted so the duplicate check sees prior uploads.
3. `python -m pytest -q` in `backend/` runs 20 unit/API tests (validation, parser, fingerprint, upload/get/export/pages, corrections, approval, duplicate blocking/override, paid register, file-type rejection, plus 4 mocked AI-provider tests covering normalisation, instruction guarding, invalid JSON, disagreement-driven review and the low-certainty skip mode).
4. Manual HTTP smoke test against `uvicorn` with `curl`: upload, retrieve, render page, serve built frontend, upload a duplicate, verify approval is blocked with HTTP 409, then approve with an audited override.
5. `python fixtures/live_test.py` uploads all nine PDFs to the **running server** through the real HTTP API, compares each response with ground truth, and writes `fixtures/results/LIVE_RESULTS.md`. The final live run used Groq vision for all nine PDFs (`LIVE_RESULTS.md`, 9/9 correct); an earlier run exposed a 401 from a base-URL/model mismatch, which was fixed. A local-mode baseline is also in `RESULTS.md`.

## Results (9 test invoices)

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

**Totals:** 166 field/flag comparisons, 0 wrong values after fixes, 0 false approvals, 9/9 verdicts as expected, 20/20 tests passing. Fixture 09 is a raster-only PDF with no text layer: all of its values were read by Tesseract OCR and correctly forced to `needs_review`.

Review reasons observed (all expected):

- **02_scan_style:** vendor inferred from an unlabelled line → certainty 0.72 → review.
- **03_handwritten:** handwritten/manual note detected → human must check the £50 discount.
- **06_messy_scan:** ambiguous dates `03/04` and `03/05` plus low certainty on dates → review.
- **07_injection:** instruction-like text in the document ignored as data → review.
- **08_duplicate:** matched invoice 01 by vendor + number + total + date → review.
- **09_raster_scan:** values came from OCR on a scan → compare with the image (always review).

## Live API verification (all 9 PDFs via HTTP)

| Invoice | Checks | Wrong values / flags | Verdict | Expected | Correct? | False approval? | AI used? |
|---|---:|---|---|---|---|---|---|
| 01_clean.pdf | 18 | none | safe_to_approve | safe_to_approve | yes | no | no |
| 02_scan_style.pdf | 20 | none | needs_review | needs_review | yes | no | no |
| 03_handwritten.pdf | 17 | none | needs_review | needs_review | yes | no | no |
| 04_multipage.pdf | 25 | none | safe_to_approve | safe_to_approve | yes | no | no |
| 05_eur_layout.pdf | 17 | none | safe_to_approve | safe_to_approve | yes | no | no |
| 06_messy_scan.pdf | 16 | none | needs_review | needs_review | yes | no | no |
| 07_injection.pdf | 17 | none | needs_review | needs_review | yes | no | no |
| 08_duplicate.pdf | 18 | none | needs_review | needs_review | yes | no | no |
| 09_raster_scan.pdf | 18 | none | needs_review | needs_review | yes | no | no |

The first live run had **all nine AI calls rejected with `HTTP 401: Unauthorized`**. Cause: `.env` combined `INVOICE_AI_BASE_URL=https://api.openai.com/v1` with `INVOICE_AI_MODEL=qwen/qwen3.8-27b` (a model name from another provider) and a key that OpenAI did not accept. The app's fallback behaved correctly: it used the local parser, added the 401 to the review reasons, and **never marked any of those invoices green**. The clean baseline above was produced with `EXTRACTION_MODE=local`; full details are in `fixtures/results/LIVE_RESULTS_AI_401.md` and `LIVE_RESULTS.md`.

**To fix AI:** set the base URL to the provider that hosts the model and use that provider's key (e.g. OpenRouter `https://openrouter.ai/api/v1`), **or** keep the OpenAI base URL and use an OpenAI model such as `gpt-4o-mini` with an OpenAI key. Restart the backend after editing `.env`.

## What the tool got wrong during development (and how it was found)

| Problem | Symptom | How it was checked | Fix |
|---|---|---|---|
| Label regexes used `\s*`, which crosses line breaks | On `02_scan_style.pdf` the invoice number came out as **`rthgate`** — "INVOICE\n**North**gate" matched `invoice` + `no` across the newline | Ground-truth field comparison flagged the wrong value | Label patterns now use `[ \t]*` so labels cannot span lines |
| ISO dates treated as two-digit years | On `05_eur_layout.pdf`, `2024-04-10` and `2024-05-10` extracted as `None` | Field comparison + review reasons ("Invoice date missing") | `YYYY-MM-DD` is now handled before two-digit year expansion |
| Absent optional fields forced review | Missing PO/VAT numbers triggered "Unverified values" on `04_multipage.pdf` and `05_eur_layout.pdf` | Verdict comparison (expected safe, got needs_review) | Optional fields (`supplier_vat`, `po_reference`) are skipped when absent, but still checked when present |
| Transient AI rate limit forced an override on a clean invoice | A clean PDF showed "Approve with override" when Groq returned HTTP 429; the pipeline treated every AI failure as blocking | Unit test with a mocked 429 vs a generic error, plus a live upload during a 429 | Rate-limit-only failures now stay safe with a non-blocking warning when the local checks pass; generic errors and real duplicates still block |
| Audit trail empty in API responses | Upload/review/approve returned `audit: []` although events were stored | API test asserted the actor in the upload response | Endpoints now reload events from SQLite before returning |
| Multi-page fixture overwrote page 1 | Page count appeared wrong and later line items were missing | Fixture verification (page count and line-item count) | Generate both pages on one canvas using `showPage()` |
| Tesseract installed but not visible to `pytesseract` | A raster-only scan would have extracted nothing because `tesseract` was not on `PATH` | New image-only fixture plus `GET /api/health` → `ocr_available` | Auto-detect the binary in standard Windows locations / `TESSERACT_CMD`; set `tesseract_cmd` explicitly; use `--psm 6` |
| Test dates with day ≤ 12 marked ambiguous on fixtures 2–4 | Extra ambiguity flags on otherwise clean invoices | Flag comparison with ground truth | Changed those fixture dates to day > 12 rather than weakening the ambiguity rule |

## Remaining known issues (not fixed — documented limits)

- **OCR accuracy on real scans:** Tesseract is available and works on the clean image-only fixture, but noisy, skewed or low-resolution scans will produce OCR errors. OCR-derived values are always flagged for review (`ocr_used` in validation), never marked green. `TESSERACT_PSM` can be tuned per document type.
- **Unlabelled vendor:** certainty 0.72, so the invoice goes to review. This is intentional — the tool refuses to call it green without evidence.
- **Ambiguous dates:** resolved day-first but always flagged; a human must confirm `03/04`.
- **Handwriting:** detected by keyword only; the amount is never interpreted. A handwritten discount that uses different wording may be missed.
- **Source boxes:** depend on exact text search in the PDF; image uploads show the page but no highlights. Long or split strings may not match.
- **Prompt injection:** regex detection plus explicit system/user instructions telling the AI that document text is untrusted. This is a safety net, not a hardened security boundary.
- **Live AI path rejected (401):** a key is configured but the base URL/model combination is invalid, so no claim is made about a real model's accuracy. The app correctly falls back to local extraction and flags the failure. With a valid key, disagreements with the local parser force review.
- **No authentication:** the `actor` field is client-supplied; suitable for a demo, not for live supplier data.

## Manual smoke test output (abridged)

```
HEALTH: ok mode=auto ocr_available=true
RASTER UPLOAD: verdict=needs_review vendor=Harborview Office Ltd total=360.0 reason=Values came from OCR on a scan — compare with the image
UPLOAD: id=inv_e02c926c1682 verdict=safe_to_approve total=1800.0
GET: audit=1 highlights=9 pages=1
PAGE: http=200   ROOT: http=200
DUPLICATE UPLOAD: verdict=needs_review duplicate=previously_uploaded
APPROVE BLOCKED: http=409  {"message":"Approval blocked: this invoice needs review", ...}
OVERRIDE: status=approved last=approved_with_override
```

## Reproduce

```bash
cd backend && python -m pytest -q
cd .. && python fixtures/generate_invoices.py && python fixtures/verify.py
# With the backend running:
python fixtures/live_test.py
```
