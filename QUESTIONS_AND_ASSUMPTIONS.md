# Questions & Assumptions

The council is a real customer, so these are the questions I would ask before rollout. The ten questions below are the same list used in the README. Where an answer was missing, the "Assumption used" column is what this prototype does. The UI also shows why an invoice needs review.

| # | Question | Why it matters | Assumption used in the prototype | Effect if the answer differs |
|---|---|---|---|---|
| 1 | Can I get some sample invoices so that I can understand what I need to work with? | Real layouts, vendors, scan quality and messy cases drive the parser/OCR and the test fixtures. | Nine deterministic PDFs: clean, scan-style, handwritten, multi-page, EUR layout, messy scan, prompt injection, duplicate and a true raster-only scan. No real council samples yet. | Use real samples to tune layout/OCR handling and regenerate the fixtures; add vendor templates if the samples show them. |
| 2 | Which fields must be extracted from the invoice? | The schema, required fields and validation rules depend on the answer. | Vendor, VAT no., invoice no., PO, invoice date, due date where printed, currency, line items (description, qty, unit price, amount), subtotal, tax, grand total, plus source snippet/page. Bank details are not extracted. Country/currency/tax are assumed UK/GBP/20% VAT, with EUR/USD detected and day-first dates plus ambiguity flags. | Add/remove fields and validation; if bank details are required, add them with strict review (high fraud risk). Adjust the schema if the council or payment system needs different fields. |
| 3 | Are there multi-invoice PDFs, or one invoice per file? | Ingestion, OCR/page handling and duplicate detection depend on it. | One invoice per file; multi-page PDFs are treated as one document; each file is fingerprinted and checked against prior uploads. | Support batch/multi-invoice PDFs and page splitting; adjust deduplication and page preview. |
| 4 | Which council-specific fields matter? Are these printed on the invoice, or added by the clerk? | Council fields may drive approval, reporting or payment routing; knowing the source prevents misreading. | No council-specific fields beyond standard invoice data are assumed. VAT and PO references are extracted, and any clerk-added fields are entered manually in the UI. | Add council fields/templates or clerk metadata; clarify whether they are printed or entered, and validate them. |
| 5 | Is there a record of previously paid invoices (supplier + invoice number + amount) I can check new ones against for duplicates? | The original incident was a double payment; a paid register is the strongest duplicate check. | A fingerprint ledger of uploads plus a seedable `POST /api/known-paid` register (starts empty); the fingerprint is based on supplier + invoice number + amount, with date handling that avoids false negatives when a date is corrected. | Import the real register and tune the fingerprint to their invoice-ID conventions; measure precision/recall on historical data. |
| 6 | What checks must an invoice pass before a clerk can approve it without worry? | Defines the review gate and what the clerk must see. | Arithmetic (line items = subtotal; qty × price = line total; subtotal + tax = total), required fields, valid/ordered dates, evidence/source, ambiguity, handwritten notes, prompt-injection text, low certainty, high value (≥£5,000) and duplicates. Text-layer PDFs are parsed; OCR-derived values are flagged; handwritten amounts are never auto-applied. Credit notes are not detected. | Tune thresholds/business rules; add credit-note/negative-amount handling and handwriting recognition or a human queue if the answer requires it. |
| 7 | Where can data be processed? Can I use a cloud LLM or must everything stay on-prem? | Supplier data and bank details are sensitive; this drives architecture and cost. | Local extraction by default; AI vision is opt-in (currently Groq, configurable to any OpenAI-compatible endpoint); no external calls without a key. The deterministic local parser remains the trust gate. | If on-prem is required, disable cloud AI or deploy the model locally; otherwise keep local-only and improve OCR/parser. |
| 8 | Any data-residency or supplier-security requirements I need to keep an eye for? | Procurement/legal compliance and supplier trust. | Demo only: no authentication, local SQLite, no encryption at rest; local-first by default; AI only if configured. Audit events store actor and UTC timestamp. | Add SSO/access control, encryption at rest, regional hosting/approved provider, and a deletion/retention workflow; align with the council's policy. |
| 9 | What is the userbase for the application? | Determines roles, UX, training and scale/volume. | One clerk (accounts team), hundreds of invoices per week; no roles/SSO yet; high-value invoices need review. | Add roles/permissions, training and workflow changes; scale infrastructure and cost (local default, AI opt-in). |
| 10 | What exact Structure data are you expecting (JSON/CSV/Grid)? | The export/import contract with the payment system depends on it. | JSON and CSV export only; no write-back; generic schema; Grid not used. | Build a named exporter/importer for the payment system's format (e.g. SAP/Xledger); add Grid export/import if required. |

## Explicitly assumed (no answer received)

- English language, GBP and UK VAT for ambiguity resolution.
- One supplier per invoice; PDFs with a text layer or OCR-able scans; one invoice per file.
- Amounts rounded to 2 decimals, tolerance 0.01.
- Demo has no authentication and uses SQLite.
- The "already paid" register starts empty.
- Handwritten amounts are never auto-applied.
- Only JSON/CSV export — no write-back and no Grid output.
- No vendor-specific templates; credit notes are not detected.
- Bank details are not extracted.

## What I would do with the answers

1. Change the export and required-field set to match the payment system (Q2, Q10).
2. Confirm tax/date rules and field requirements with real historical invoices before accepting any "green" verdict (Q2, Q6).
3. Decide local-only vs vision based on the data-policy answer (Q7) and the userbase/volume (Q9).
4. Import the real paid-invoice register and measure duplicate-detection precision/recall on historical data (Q5).
5. Add auth, roles and dual authorization before live supplier data (Q8, Q9); add council-specific fields if they are printed or clerk-added (Q4); add handwriting/credit-note handling if needed (Q3, Q6).
