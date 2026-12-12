# Invoice Reader: Ajith

An AI-assisted invoice-reading tool for a council accounts team. Upload a PDF or scan, see the extracted fields **with the source text and page highlighted**, and get a clear verdict: **Safe to approve** or **Needs review**. The tool also detects duplicate invoices — the failure that prompted the project.

> **Trust principle:** the clerk decides. Nothing here auto-pays anything. The verdict is driven by deterministic checks (arithmetic, required fields, evidence, ambiguity, duplicates), not by an LLM's self-reported confidence.

See also: [PLAN.md](PLAN.md) · [Questions & Assumptions](QUESTIONS_AND_ASSUMPTIONS.md) · [Verification log](VERIFICATION_LOG.md)

---

## The problem, in my words

A city council's accounts team receives hundreds of supplier invoices a week as PDFs and scans. Staff retype them into the payment system, and mistakes slip through; last month one invoice was paid twice. The council wants a small web tool that uses AI to read an invoice and produce structured data a clerk can trust — vendor, invoice number, dates, line items and totals — and can clearly see what is safe to approve and what needs a human look.

## Questions I asked (and the answers), and questions I'd still ask

The council did not answer these before I built the prototype, so I made explicit assumptions and carried on. The full 14-question table — why each matters, the assumption used, and what changes if the answer differs — is in [QUESTIONS_AND_ASSUMPTIONS.md](QUESTIONS_AND_ASSUMPTIONS.md).

| Question | Assumption used in the prototype |
|---|---|
| Which payment system and import format? | Generic JSON + CSV export; no write-back |
| Which country, currency, tax regime? | UK, GBP, 20% VAT; EUR/USD detected from symbols; day-first dates with ambiguity flags |
| Can invoice data go to a third-party AI API? | Local by default; vision is opt-in; no external calls without a key |
| Is duplicate detection needed against the paid register? | Fingerprint ledger plus a seedable paid-invoice register (starts empty) |
| What is the approval workflow / roles? | One clerk; ≥£5,000 needs review; override requires a note; no roles yet |
| Is an audit trail required / retention? | SQLite events with actor and UTC timestamp; no retention policy yet |
| Languages, vendors, standard templates? | English only; no vendor-specific templates |
| Volumes and cost ceiling? | Hundreds/week; local mode by default; AI opt-in |

**Questions I'd still ask:** the payment system's exact import schema and required fields; an export of the real paid-invoice register; data-protection/retention rules for supplier bank details; whether two-person approval is required above a value threshold; the true invoice mix (scans vs text, languages, credit notes); and the acceptable false-"safe" rate, agreed with the council.

---

## What I built and how to run it

### Run it

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API docs: <http://localhost:8000/docs> · health: <http://localhost:8000/api/health>

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The frontend calls `http://localhost:8000` by default. To point it elsewhere, set `VITE_API_URL` before building (e.g. `VITE_API_URL=https://api.example.com npm run build`).

### OCR and AI extraction

- **OCR:** Tesseract 5.5.3 is installed at `C:\Program Files\Tesseract-OCR\tesseract.exe` and has been added to your **user PATH** (new terminals will see `tesseract`). The app also auto-detects it and overrides via `TESSERACT_CMD`; tune layout mode with `TESSERACT_PSM` (default `6`). Check `GET /api/health` for `ocr_available`.
- **AI (currently configured for Groq):** `.env` uses `INVOICE_AI_BASE_URL=https://api.groq.com/openai/v1` and `INVOICE_AI_MODEL=qwen/qwen3.8-27b`, which accepts page images. The backend loads `.env` automatically. A `User-Agent` header is sent because Groq's Cloudflare layer rejects requests without one. Any OpenAI-compatible endpoint works (OpenAI, OpenRouter, Together, vLLM); set the matching base URL, model and key. With a key, invoice pages and the text layer are read by the AI **and** the deterministic local parser; disagreements force review. Model confidence is never used. `AI_ONLY_WHEN_UNCERTAIN=true` calls AI only for flagged invoices. With no key, extraction is fully local.

## How I checked it works

**Results:** 9/9 verdicts as expected (166 field/flag comparisons, 0 wrong values, 0 false approvals); the live API run with Groq vision matched all nine invoices; 20/20 backend tests pass; manual smoke tests confirmed duplicate approval is blocked with 409 and an override is audited; UI checks covered the loading screen, approve vs override (including the rate-limit warning), and the logo/bottom upload button. The full fixture table, live results and failure history are in [VERIFICATION_LOG.md](VERIFICATION_LOG.md).

### Reproduce the checks

```bash
cd backend && python -m pytest -q
cd .. && python fixtures/generate_invoices.py && python fixtures/verify.py
# With the backend running, test the real HTTP API (and live AI if configured):
python fixtures/live_test.py
```

`verify.py` regenerates a ground-truth comparison table in `fixtures/results/RESULTS.md` and raw results in `verification_results.json`. `live_test.py` uploads all fixtures to `http://127.0.0.1:8000` and writes `fixtures/results/LIVE_RESULTS.md`.

Uploaded files are stored as `backend/data/uploads/inv_<id>.pdf` (renamed to the internal ID); the original filename is kept in the database and shown in the UI. `backend/data` is gitignored.

---

### What it does

| Feature | Implementation |
|---|---|
| Upload | PDF / PNG / JPG / TIFF / BMP / WEBP, 10 MB limit, per-IP rate limit |
| Loading state | Full-screen screen while checking: spinner, filename, and four steps (upload → read → check totals/dates → duplicates) |
| Another upload | Clicking the IR logo (or the "← Upload another" button at the bottom) returns to the upload page |
| Extraction | Vendor, VAT no., invoice no., PO, dates, currency, line items, subtotal, tax, grand total — each with a source snippet and page. AI vision + local parser run together when a key is configured |
| Source highlights | PDF text is searched on the rendered page; boxes are overlaid on the preview |
| Certainty | Derived from label quality, evidence presence, ambiguity, OCR use and extractor agreement — **never from the model's own confidence claim** |
| Validation | Line items = subtotal; qty × price = line total; subtotal + tax = total; dates valid and ordered; required fields present |
| Review flags | Ambiguous dates, handwritten notes, prompt-injection text, low certainty, missing evidence, high value (default £5,000); a transient AI rate limit is shown as a warning and does not block approval when the local checks pass |
| Duplicate detection | SHA-256 fingerprint of vendor + invoice no. + total + date, checked against all prior uploads and an importable paid-invoice register |
| Clerk workflow | Editable fields and line items, save corrections, approve with audited override reason |
| Export | JSON or CSV download |
| Audit trail | Upload, correction, approval and override events with actor and UTC timestamp |

### API

- `POST /api/invoices/upload` (multipart: `file`, `clerk`)
- `GET /api/invoices/{id}` · `GET /api/invoices`
- `GET /api/invoices/{id}/pages/{n}` — rendered PNG for preview
- `POST /api/invoices/{id}/review` — save field corrections
- `POST /api/invoices/{id}/approve` — blocks a flagged invoice unless `force: true` with a note
- `GET /api/invoices/{id}/export?format=json|csv`
- `POST /api/known-paid` — seed the already-paid register
- `GET /api/health` · `GET /api/config`

---

## Design choices

1. **Evidence first.** Every extracted value carries the exact words it came from and a page number, and PDF fields are highlighted on the rendered page. A clerk can verify in seconds instead of re-reading the whole invoice.
2. **Deterministic trust gate.** Arithmetic and completeness checks decide the verdict. Model confidence is not trusted — it is well known to be over-confident on document extraction. This directly addresses the "false green" failure mode.
3. **Local by default, AI when configured.** The demo needs no API key and sends no data anywhere. With a key, an OpenAI-compatible vision model reads the invoice and its output is cross-checked against the local parser — never trusted blindly. `AI_ONLY_WHEN_UNCERTAIN=true` limits AI calls to flagged invoices.
4. **Duplicates are a first-class feature.** The council's incident was a double payment, so the fingerprint ledger and paid register are in the MVP, not deferred.
5. **Human corrections are data.** Edits are applied, audited and re-validated; approving a flagged invoice requires an explicit reason and is recorded.
6. **Small, boring stack.** FastAPI + SQLite + React/Vite. No DB server, no queue, no auth dependency for the demo — easy to run and easy to hand over.

### Configuration

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_PATH` | `backend/data/invoices.db` | SQLite database |
| `DATA_DIR` | `backend/data` | Uploads and DB |
| `EXTRACTION_MODE` | `auto` | `local`, `auto` (AI if key set), `ai`/`vision` (AI required) |
| `INVOICE_AI_API_KEY` / `OPENAI_API_KEY` | unset | Enables AI extraction |
| `INVOICE_AI_PROVIDER` | `openai_compatible` | Provider label shown in the UI |
| `INVOICE_AI_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible endpoint |
| `INVOICE_AI_MODEL` | `gpt-4o-mini` | Vision model |
| `AI_TIMEOUT` / `AI_MAX_RETRIES` | `120` / `2` | Request timeout and transient-error retries |
| `AI_TEMPERATURE` | `0` | Model temperature |
| `AI_USER_AGENT` | `Mozilla/5.0 ... InvoiceReader/2.0` | Header required by some gateways (Groq/Cloudflare) |
| `AI_ONLY_WHEN_UNCERTAIN` | `false` | Only call AI when the local parse is flagged |
| `TESSERACT_CMD` | auto-detected | Path to `tesseract.exe` if not on PATH |
| `TESSERACT_PSM` | `6` | Tesseract page segmentation mode |
| `HIGH_VALUE_THRESHOLD` | `5000` | Value above which review is mandatory |
| `MIN_CERTAINTY` | `0.85` | Certainty below which review is required |
| `MAX_UPLOAD_BYTES` | `10485760` | Upload limit |
| `UPLOAD_RATE_LIMIT` | `30` | Uploads per minute per IP |
| `CORS_ORIGINS` | localhost:5173 | Comma-separated origins |
| `VITE_API_URL` | `http://localhost:8000` | Frontend → backend base URL |

---

## Assumptions I made

- **English-language invoices only.** GBP + 20% VAT assumed for ambiguity handling; EUR/USD detection works from symbols.
- **OCR is available but not perfect.** A true image-only PDF fixture (`09_raster_scan.pdf`) is read through Tesseract and always flagged for review. The "scan-style" fixtures (02, 06) are synthetic PDFs with embedded text plus visual noise — they test parser robustness, not OCR. Real OCR errors are expected; OCR-derived values are flagged rather than called safe.
- **Handwritten amounts are never trusted.** They are detected by keywords and flagged; the values are not interpreted.
- **Heuristic parser, not a general OCR model.** It handles labelled fields and simple line-item tables. Highly custom layouts, multi-column tables or unusual date formats will be flagged (or misread) and need a human. See the verification log for observed failures.
- **Prompt-injection defence is a regex check plus explicit system/user instructions** telling the AI that document text is untrusted, not a hardened sandbox. Treat AI output as untrusted.
- **Source highlighting uses text search.** It works for PDFs with a text layer; image uploads show the picture but no boxes.
- **No authentication, SSO or role separation** in the demo. The `actor` is supplied by the client. Production must add identity and access control.
- **SQLite is for demo volume.** For hundreds/week with multiple app instances, use a managed DB and object storage.
- **Cost:** local mode is free. With an AI key, expect roughly 1–3 image calls per invoice; at hundreds of invoices/week this is usually a few dollars per month at mini-model pricing. Use `AI_ONLY_WHEN_UNCERTAIN=true` to reduce calls. Confirm current provider pricing before rollout.
- **No payment-system write-back.** Export JSON/CSV only; the import format must be confirmed with the council.

- **Smaller assumptions:** amounts rounded to 2 decimals with a 0.01 tolerance; one supplier per invoice; the "already paid" register starts empty; handwritten amounts are never auto-applied.

Known limits are included above; the verification log records the failures found during development.

Full list with rationale: [QUESTIONS_AND_ASSUMPTIONS.md](QUESTIONS_AND_ASSUMPTIONS.md).

---

## Deployment

- **Frontend:** Vercel, framework preset Vite, `VITE_API_URL` set to the backend URL.
- **Backend:** single container on Render/Railway with a persistent volume for `backend/data` (SQLite + uploads). Build from `backend/requirements.txt`, start with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. A `Dockerfile` is included.
- **Single-container alternative:** `npm run build` in `frontend`, then start the backend; `app.main` mounts `frontend/dist` at `/` when present, so one container serves both.
- **Free tier caveat:** verify current terms before committing — Railway's free tier is trial-credit based and Render's free web services spin down. Use a small paid persistent plan for anything real.
- Never expose `INVOICE_AI_API_KEY` to the browser. Set `CORS_ORIGINS` to the deployed frontend origin.

---

## How I used AI tools

- A coding agent (OpenCode) was used to review the original plan, propose the revision, write the backend/frontend code, generate the fixture invoices, write the tests and documentation, and iterate on bugs found by the verification run. Every submitted line was reviewed and run locally.
- **Inside the product**, a real extractor uses Groq's OpenAI-compatible API with `qwen/qwen3.8-27b` (configured in gitignored `.env`). The live 9-invoice run used it and matched ground truth 9/9. Its output is normalised, cross-checked against the deterministic local parser, and disagreements force review; it is never given trust by its own confidence claim. The local parser remains the trust gate and works with no key. An earlier live run exposed a 401 caused by a base-URL/model mismatch; it was fixed, and the final live run used Groq successfully.
- No model was asked to "estimate confidence"; the certainty numbers shown in the UI are computed by the application's own rules.

## What I'd do next with more time

- Add authentication, roles and two-person approval above a value threshold; tamper-evident audit logging and a retention policy.
- Move to a managed database and object storage, with background jobs for hundreds of invoices a week.
- Build a payment-system exporter/import adapter (and, if the council wants it, bank-detail extraction with strict review rules — high fraud risk).
- Improve OCR/layout handling, add more languages and vendor-specific templates, and detect credit notes/negative amounts.
- Add monitoring, cost tracking per invoice, and a persistent deployment; record a 3–5 minute demo video.

## Demo: <link to a 3–5 minute video>

No public deployment or screen recording is linked yet. Run it locally with the steps above and open <http://localhost:8000>. A 3–5 minute walkthrough: (1) upload a clean invoice → green "Safe to approve" / "Approve invoice"; (2) upload a flagged scan or injection attempt → amber "Needs review" with the reasons; (3) show the override reason and the approval audit; (4) show a duplicate being blocked; (5) export JSON/CSV. Add the recording or live link here when available.
