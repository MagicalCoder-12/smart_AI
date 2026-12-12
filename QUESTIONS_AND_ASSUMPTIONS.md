# Questions & Assumptions

The council is a real customer, so these are the questions I would ask before rollout. Where an answer was missing, the "assumed" column is what this prototype does. Nothing here is a mystery to the user: the UI shows why an invoice needs review.

| # | Question I would ask | Why it matters | Assumption used in the prototype | Effect if the answer differs |
|---|---|---|---|---|
| 1 | Which payment system and what exact import format? | Export format, required fields, validation rules | Generic JSON + CSV export | Add a named exporter (SAP/Xledger/etc.) before go-live |
| 2 | Which country, currency and tax regime? | VAT/GST handling, date conventions | UK, GBP, 20% VAT; EUR/USD detected from symbols; day-first dates with ambiguity flags | Change tax fields/rates and date preference; avoid silent day/month guesses |
| 3 | Can invoice data be sent to a third-party AI API? Any DPA, data region or retention rule? | Supplier bank details and commercial data are sensitive | No external calls by default; vision is opt-in | If external AI is forbidden, stay in local mode and improve OCR/parser instead |
| 4 | Is duplicate detection needed against the existing paid-invoice register? Can we get an export? | The original incident was a double payment | Fingerprint ledger of uploads + `POST /api/known-paid` to seed a register | Import the real register and tune the fingerprint to include their invoice-ID conventions |
| 5 | What is the approval workflow? Single clerk or two-person authorization? | Who can approve, value bands | One clerk; high-value (≥5,000) invoices always need review; override requires a note | Add roles, value bands and dual authorization |
| 6 | Is an audit trail required? Retention period? | Accountability for corrections and approvals | Events stored in SQLite with actor and UTC timestamp | Add tamper-evident logging and retention policy |
| 7 | What languages and vendors dominate? Are there standard templates? | Parser and prompt accuracy | English only; no vendor-specific templates | Add language support and per-vendor templates |
| 8 | What are volumes and peak days? Cost ceiling per 1,000 invoices? | Hosting and API budget | Hundreds/week; local mode by default | Size infrastructure and decide whether vision is worth the cost |
| 9 | What is the acceptable false-"safe" rate? | A wrong green verdict is worse than an extra review | Zero tolerance in design: any unverified value blocks green | Tune thresholds with the council using the verification log |
| 10 | Do you process the same vendors repeatedly? | Vendor master data could improve extraction | No vendor cache | Add a vendor dictionary and cached defaults |
| 11 | Are bank details, PO numbers or VAT numbers required by the payment system? | Schema completeness | Extracts VAT and PO references; **does not extract bank details** | Add bank-account fields with strict review rules (high fraud risk) |
| 12 | Security requirements: encryption at rest, access control, residency, deletion? | Procurement and legal compliance | Demo only: no auth, local SQLite, no encryption at rest | Add SSO, encrypted storage, regional hosting and deletion workflow |
| 13 | Are scanned invoices mostly text or handwriting? | OCR vs human handling | Text scans via Tesseract (optional); handwritten notes flagged, not interpreted | Add handwriting recognition service or a dedicated human queue |
| 14 | Do suppliers ever send multi-page invoices or credit notes? | Pagination and document type handling | Multi-page PDFs supported; credit notes not detected | Add document-type classification and negative amounts |

## Explicitly assumed (no answer received)

- English language, GBP and UK VAT for ambiguity resolution.
- One supplier per invoice; PDFs with a text layer or OCR-able scans.
- Amounts rounded to 2 decimals, tolerance 0.01.
- Demo has no authentication and uses SQLite.
- The "already paid" register starts empty.
- Handwritten amounts are never auto-applied.
- Only JSON/CSV export — no write-back to the payment system.

## What I would do with the answers

1. Change the export and required-field set to match the payment system (Q1, Q11).
2. Confirm tax/date rules with real historical invoices before accepting any "green" verdict (Q2).
3. Decide local-only vs vision based on the data-policy answer (Q3) and the cost ceiling (Q8).
4. Import the real paid-invoice register and measure duplicate-detection precision/recall on historical data (Q4).
5. Add auth, roles and dual authorization before processing live supplier data (Q5, Q6, Q12).
