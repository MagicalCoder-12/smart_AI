# Invoice Reader — Project Plan (v2)

> **Revision note (v2):** The v1 plan was reviewed against the challenge and revised. The main changes are: duplicate payment detection is now in scope (it was the reason the council asked for the tool); LLM self-reported confidence is no longer the trust gate — deterministic checks, source evidence and cross-validation are; fields are editable with an audit trail; VAT/currency and data-residency questions were added; multi-page invoices are supported; in-memory storage was replaced with SQLite so approvals and duplicates persist. See §15 for the full changelog.

---

## 1. Problem statement

A city council accounts team receives hundreds of supplier invoices a week (PDFs and scans). Staff retype them into the payment system; errors slip through and **one invoice was paid twice**.

Goal: an AI-assisted tool that extracts structured invoice data, shows the clerk *where each value came from*, and clearly separates "safe to approve" from "needs a human look". Duplicate payment prevention is a first-class requirement, not a future nice-to-have.

## 2. Scope

### In MVP
- Upload PDF or image (multi-page PDFs supported)
- Extract: vendor, supplier VAT number, invoice number, invoice date, due date, PO reference, currency, line items, subtotal, tax/VAT, grand total
- **Source evidence** for every field (quoted source text, page number, highlighted region on the rendered invoice)
- Indicative extraction certainty per field — explicitly *not* a model self-confidence score
- Deterministic validation: arithmetic, dates, required fields, ambiguity flags, prompt-injection detection
- **Duplicate detection** against previously seen/approved invoices and an importable "already paid" register
- Editable fields; clerk corrections are saved and audited
- Clear verdict: `Safe to approve` / `Needs review`, with the reasons listed
- Export JSON/CSV; approval workflow with actor and timestamp audit trail
- Simple web UI

### Explicitly out of scope for MVP (documented as limits)
- Non-English invoices (English only)
- Handwritten amounts: detected and flagged for review, never auto-applied
- Automatic vendor master-data lookup
- Authentication/SSO (demo only), multi-level approvals
- Writing back into the council's payment system (export only)

## 3. Architecture

### Frontend — React + Vite
- Drag-and-drop upload with file-type/size validation
- Invoice preview: rendered PDF page (or image) with clickable field-source highlights
- Editable extracted-field table with certainty chips and evidence snippets
- Editable line-item table (add/remove rows)
- Verdict banner with review reasons and duplicate warning
- Save-corrections / Approve / Export actions; expandable audit trail

### Backend — Python FastAPI
- `POST /api/invoices/upload`, `GET /api/invoices/{id}`, `GET /api/invoices`
- `POST /api/invoices/{id}/review` (save corrections), `POST /api/invoices/{id}/approve`
- `GET /api/invoices/{id}/pages/{n}` (rendered page PNG for preview/highlights)
- `GET /api/invoices/{id}/export?format=json|csv`
- `POST /api/known-paid` (seed the already-paid register)
- SQLite persistence: `invoices`, `events` (audit trail), `known_paid` (duplicate register)

### Extraction pipeline
1. **Document layer:** PyMuPDF extracts embedded text per page and renders pages for preview; PIL handles image uploads.
2. **OCR layer (optional):** Tesseract for raster-only scans when installed; absence is reported, never silently assumed.
3. **Local heuristic parser (default):** labelled-field regexes, table-row parsing, currency/VAT detection, date parsing with ambiguity flags, evidence snippets.
4. **AI provider (optional, implemented):** any OpenAI-compatible chat/completions endpoint (OpenAI, Groq, OpenRouter, Together, vLLM) when `INVOICE_AI_API_KEY` is set. Sends page images + text layer, requests JSON with quoted evidence and page numbers, retries transient errors, and explicitly treats document text as untrusted.
5. **Cross-check:** with a key, AI and local extraction both run by default; disagreements force review. `AI_ONLY_WHEN_UNCERTAIN=true` calls AI only for flagged invoices.
6. **Validation & verdict:** deterministic arithmetic/date/required-field checks plus certainty and evidence thresholds.
7. **Duplicate check:** fingerprint (vendor + invoice number + total + date) against SQLite and the known-paid register.

### Certainty model (why it is trustworthy)
No "confidence" number comes from the AI model's own estimate — those are poorly calibrated, and any model-reported confidence is discarded during normalisation. Certainty is derived from: explicit label match (+), currency symbol present (+), parse from unlabelled/first-line text (−), ambiguous date (−), OCR-only source (−), and local-vs-AI disagreement (review flag). Every field also carries the exact source snippet and page so the clerk can verify it in seconds.

## 4. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Frontend | React + Vite | Fast dev, simple deploy |
| Backend | Python FastAPI | Async, easy file upload and testing |
| PDF/text | PyMuPDF (`fitz`) | Text + page rendering in one library |
| Image/OCR | Pillow, optional Tesseract | Works without OCR for digital PDFs |
| Vision AI | OpenAI-compatible endpoint, opt-in via env | Better on messy documents; optional so the demo runs with no key |
| Storage | SQLite | Persists approvals, audit trail and duplicate ledger with zero infra |
| Hosting | Vercel (frontend) + Render/Railway container (backend) | Free/cheap tiers; verify current terms before committing |

## 5. Data schema (v2)

```json
{
  "id": "inv_8f3c...",
  "filename": "acme-invoice.pdf",
  "status": "pending | approved | corrections_saved",
  "verdict": { "decision": "safe_to_approve | needs_review", "reasons": ["..."] },
  "extraction_mode": "local | local+ai | local+ai-fallback",
  "fields": {
    "vendor":            { "value": "Acme Corp Ltd", "certainty": 0.99, "evidence": "Acme Corp Ltd", "page": 1 },
    "supplier_vat":      { "value": "GB123456789", "certainty": 0.97, "evidence": "VAT No: GB123456789", "page": 1 },
    "invoice_number":    { "value": "INV-2024-001", "certainty": 0.99, "evidence": "Invoice No: INV-2024-001", "page": 1 },
    "invoice_date":      { "value": "2024-01-15", "certainty": 0.95, "evidence": "Invoice Date: 15/01/2024", "page": 1 },
    "due_date":          { "value": "2024-02-15", "certainty": 0.95, "evidence": "Due Date: 15/02/2024", "page": 1 },
    "po_reference":      { "value": "PO-7781", "certainty": 0.9, "evidence": "PO: PO-7781", "page": 1 },
    "currency":          { "value": "GBP", "certainty": 0.99, "evidence": "£", "page": 1 },
    "subtotal":          { "value": 1500.00, "certainty": 0.99, "evidence": "Subtotal £1,500.00", "page": 1 },
    "tax":               { "value": 300.00, "certainty": 0.99, "evidence": "VAT (20%) £300.00", "page": 1 },
    "grand_total":       { "value": 1800.00, "certainty": 0.99, "evidence": "Total Due £1,800.00", "page": 1 },
    "line_items": [
      { "description": "Consulting services", "quantity": 10, "unit_price": 150.00,
        "total": 1500.00, "certainty": 0.95, "evidence": "Consulting services 10 £150.00 £1,500.00", "page": 1 }
    ]
  },
  "highlights": [ { "field": "grand_total", "page": 1, "x0": 0.62, "y0": 0.81, "x1": 0.94, "y1": 0.84 } ],
  "validation": {
    "line_items_sum_matches_subtotal": true,
    "line_totals_match_qty_x_price": true,
    "subtotal_plus_tax_equals_total": true,
    "dates_valid_and_ordered": true,
    "required_fields_present": true,
    "ambiguous_dates": [],
    "injection_text_detected": false,
    "duplicate": null
  },
  "audit": [ { "ts": "...", "actor": "clerk1", "action": "uploaded", "details": "..." } ]
}
```

## 6. Review logic

**Safe to approve** only when *all* of the following hold:
- every required field is present with certainty ≥ 0.85 and non-empty evidence;
- all arithmetic and date checks pass;
- no ambiguous dates, injection text or duplicate match;
- grand total is below the configured high-value threshold (env `HIGH_VALUE_THRESHOLD`, default £5,000).

**Needs review** when any check fails. Reasons are shown to the clerk, never hidden. Above the high-value threshold the verdict is always review, regardless of certainty. Approval of a "needs review" invoice requires an explicit override with a note, which is recorded in the audit trail.

## 7. Duplicate detection

- Fingerprint = SHA-256 of normalised `vendor | invoice_number | total | invoice_date`.
- On upload, compare against `invoices` (all previously seen) and `known_paid`.
- Matching invoice → verdict `needs review` with "Possible duplicate of <id> (status <status>, seen <date>)".
- On approval, add the fingerprint to `known_paid` so a later copy of the same invoice is caught even if the original was processed elsewhere.
- `POST /api/known-paid` allows the council's existing paid-invoice register to be imported for a real cross-check.

## 8. Questions for the council

1. Which payment system (SAP, Oracle, Xledger, custom)? What exact import format is required?
2. Which country/jurisdiction, currency and tax regime (UK VAT, EU VAT, GST, sales tax)?
3. Can invoice data (including supplier bank details) be sent to an external AI API? Is there a DPA and a required data region?
4. Do you need duplicate detection against the existing paid-invoice register? Can you provide an export?
5. What is the approval workflow — single clerk, two-person authorisation, value bands?
6. Is an audit trail required (who extracted, corrected, approved, and when)? Retention period?
7. What languages and vendors dominate? Are there common templates we can pre-configure?
8. What are your volumes and peak days? What is the cost ceiling per 1,000 invoices?
9. What is the acceptable false-"safe" rate? (A wrong green verdict is worse than an extra review.)
10. Do you process the same vendors repeatedly (vendor master data / cached defaults)?
11. Are supplier bank details / PO numbers required by the payment system?
12. What are the security requirements: encryption at rest, access control, data residency, retention/deletion?

## 9. Assumptions (where answers are missing)

- English-language invoices; GBP and UK VAT by default, with EUR/USD detection supported.
- Single supplier per invoice; multi-page supported.
- Handwritten notes are flagged, not trusted.
- Demo has no authentication; production must add it.
- SQLite is sufficient for the demo volume; production would use a managed DB.
- No AI API key is configured by default, so the demo runs fully locally with the heuristic parser. With a key in `.env`, AI extraction is enabled by default and cross-checked against the local parser.
- The "already paid" register is empty until seeded.
- Amounts are rounded to 2 decimals; tolerance £0.01.

## 10. Test plan (5+ invoices, with ground truth)

| # | Invoice | What it tests |
|---|---|---|
| 1 | Clean digital PDF | Happy path, all fields labelled, GBP/VAT |
| 2 | Scan-style PDF | Low contrast, slight rotation, noise overlay |
| 3 | Handwritten discount note | Note detected and flagged for review, not applied |
| 4 | Multi-page invoice | Line items split over two pages |
| 5 | Unusual layout / EUR | Different label order, non-GBP currency |
| 6 | Messy scan | Coffee stain, partial text, ambiguous date |
| 7 | Prompt injection | Document text tries to change the extraction; ignored and flagged |
| 8 | Duplicate pair | Same invoice uploaded twice → second flagged as duplicate |

**Verification method:** every fixture has a hand-written `ground_truth.json`. `scripts/verify.py` runs extraction on each and compares field-by-field, recording:
- correct / wrong / missing values,
- **false approvals** (verdict green while a field is wrong — the dangerous error),
- review reasons and whether the right ones fired,
- duplicate detection result.

Results are written into `VERIFICATION_LOG.md` with what went wrong and how it was checked. Synthetic "scan-style" fixtures use embedded text plus visual noise; real raster scans require Tesseract, which is optional and documented as a limit.

## 11. Deployment

- Frontend: Vercel (free tier, auto-deploy from GitHub). Set `VITE_API_URL`.
- Backend: single Docker container on Render or Railway persistent-disk plan; SQLite file on persistent volume. Verify current free-tier terms — Railway's free tier is trial-credit based and Render free services spin down.
- Environment: `INVOICE_AI_API_KEY` (optional), `INVOICE_AI_BASE_URL`, `INVOICE_AI_MODEL`, `EXTRACTION_MODE`, `HIGH_VALUE_THRESHOLD`, `CORS_ORIGINS`, `DATABASE_PATH`, `TESSERACT_CMD`/`TESSERACT_PSM` (Tesseract 5.5 installed locally and auto-detected).
- API keys stay server-side; upload size limit (10 MB), allowed MIME types, and basic rate limiting.

## 12. Timeline (revised)

| Phase | Task | Estimate |
|---|---|---|
| 1 | Backend: FastAPI, SQLite, extraction pipeline, validation, duplicates | 4–5 h |
| 2 | Frontend: upload, editable review UI, preview highlights, audit | 4–5 h |
| 3 | Fixtures + verification script + verification log | 2–3 h |
| 4 | README, Questions & Assumptions, deployment config | 1–2 h |
| 5 | Deploy + smoke test | 1 h |
| **Total** | | **12–16 h** |

## 13. Risks & mitigations

| Risk | Mitigation |
|---|---|
| LLM self-confidence misleads clerk | No self-reported confidence in verdict; evidence + deterministic checks + cross-validation |
| Duplicate payment recurs | Fingerprint ledger + known-paid register + always-review on duplicate |
| Messy scans fail | Deskew/contrast preprocessing, OCR fallback, honest review flags |
| Sensitive data sent to third party | Vision mode opt-in and off by default; document DPA/data-residency question |
| Prompt injection in document | Explicit system-prompt defence + injection pattern detection + local/vision cross-check |
| API cost | Local mode by default; `AI_ONLY_WHEN_UNCERTAIN=true` limits calls to flagged invoices; cost estimate in README |
| Free-tier changes / cold starts | Persistent-disk paid tier fallback documented; health endpoint for monitoring |

## 14. Success criteria

- ✅ Clerk uploads an invoice and sees extracted fields with evidence and source highlights
- ✅ Certainty, validation reasons and duplicate warnings are visible and explainable
- ✅ Clerk can correct fields; corrections and approvals are audited
- ✅ 5+ test invoices including messy ones, with ground truth and a verification log
- ✅ Duplicate invoice is detected
- ✅ Deployed with a live link (or screen recording if deployment is blocked)
- ✅ README + Questions & Assumptions + verification log in the repo
- ✅ README states how AI tools were used

## 15. Revision changelog (v1 → v2)

| Change | Reason |
|---|---|
| Duplicate detection added to MVP | It was the stated incident; v1 explicitly excluded it |
| LLM self-confidence replaced with evidence-based certainty | Self-reported confidence is unreliable; false-green is the dangerous error |
| Editable fields + approval audit added | v1 showed review badges but gave clerks no way to correct values |
| VAT number, currency and jurisdiction questions added | Schema used USD/"tax"; a council is likely GBP/VAT |
| Data residency / DPA question added | Real supplier invoices contain sensitive data |
| Multi-page supported | v1 assumed single page but tested multi-page |
| SQLite instead of in-memory | Approvals, audit and duplicates must survive restarts |
| Ground-truth methodology + false-approval metric added | "Document what got wrong" needed a measurable method |
| Source highlights added to UI | Verification must be fast; clerk sees where values came from |
| Timeline raised from 8–11 h to 12–16 h | Added scope makes v1 estimate unrealistic |
