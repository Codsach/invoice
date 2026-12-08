# Questions for the Council & Prototype Assumptions

This document lists the clarifying questions I would ask the council accounts team before building a production system, alongside the assumptions made for this prototype, why each assumption was chosen, how it shaped the implementation, and what would change in production.

---

### 1. File Formats and Size Limits
- **Question:** What file formats (e.g., PDF, PNG, JPG, multi-page TIFF, email attachments) and maximum file sizes or page counts do suppliers actually send?
- **Assumption:** Single-file uploads of PDF, PNG, or JPG/JPEG up to `10 MB`, `10` PDF pages, and `25,000,000` image pixels.
- **Why:** Covers standard digital/scanned invoices while protecting a small server from oversized payloads or decompression bombs.
- **Effect on Implementation:** Enforced bounded chunked reads, magic-byte validation, `MAX_PDF_PAGES`, and `MAX_IMAGE_PIXELS` in `file_validator.py` and `text_extractor.py`.
- **What Changes in Production:** Support multi-page TIFFs or email/ZIP ingestion if needed, and tune limits against actual council invoice sizes.

### 2. Currencies and Regional Date/Number Formats
- **Question:** Does the council process only `GBP` invoices, or also foreign-currency suppliers? How should ambiguous symbols (`$`) or ambiguous dates (`04/05/2026`) be interpreted?
- **Assumption:** Support an explicit ISO 4217 precision table (`GBP`, `EUR`, `USD`, `CAD`, `AUD`, `NZD`, `CHF` at 2 decimal places / `±0.01`; `JPY`, `KRW` at 0 decimal places / `±1`). Unambiguous symbols (`£` → `GBP`, `€` → `EUR`) are mapped; bare `$` or `¥` and unsupported currencies are flagged `uncertain`. Dates prefer `DD/MM/YYYY` (UK council context) when numeric.
- **Why:** Assuming 2 decimal places for all currencies or guessing `$` = `USD` risks silent financial errors.
- **Effect on Implementation:** Implemented `validators/currencies.py`; unsupported/ambiguous currencies force precision-dependent math checks to `unverifiable` and trigger `review_required`.
- **What Changes in Production:** Configure council-approved currency list and supplier-level default locale/currency profiles.

### 3. Historical Records for Duplicate Checking
- **Question:** How far back must duplicate checks look (e.g., 12 months, 7 years), and does the council's existing payment/ERP system hold the authoritative ledger?
- **Assumption:** The prototype checks only records processed within its own `RegistryRepository` (in-memory for hosted demo, local SQLite for local dev).
- **Why:** A take-home prototype has no access to the council's live AP/ERP database, and free-tier hosts use ephemeral filesystems.
- **Effect on Implementation:** Built `RegistryRepository` (`InMemoryRegistryRepository` and `SQLiteRegistryRepository`) and disclosed clearly in UI and `README.md` that hosted mode resets on restart.
- **What Changes in Production:** Query a persistent database (e.g., managed Postgres) synchronized with or backed by the council's AP/ERP invoice history.

### 4. Missing Invoice Numbers
- **Question:** How should utility bills, receipts, or invoices without an invoice number be handled for duplicate detection?
- **Assumption:** A missing `invoice_number` prevents a `confirmed` duplicate match, triggers `required_fields` failure (`review_required`), and falls back to `potential` matching on `vendor_name + grand_total + invoice_date` (or `file_sha256`).
- **Why:** Without a unique invoice number, two legitimate recurring monthly bills for the same amount could otherwise be falsely confirmed as duplicates.
- **Effect on Implementation:** Enforced in `duplicate_detection/matcher.py` and `validators/financial.py`.
- **What Changes in Production:** Add supplier-specific rules (e.g., account number + billing period) for recurring utility statements.

### 5. Uncertain OCR and Extraction Handling
- **Question:** When a scan is blurry or the AI/OCR extraction is uncertain, should the system block submission or allow clerk correction?
- **Assumption:** Never trust LLM confidence scores. Require `source_text` verification against extracted document text; flag unmatched, fallback-extracted, or LLM-vs-regex-disagreeing fields as `uncertain` and allow inline clerk correction.
- **Why:** Silently passing unverified AI guesses into a payment system is a primary business risk.
- **Effect on Implementation:** `evidence.py` independently verifies `RawInvoiceExtraction` against `raw_text` into `InvoiceData`; `page.tsx` lets clerks edit and re-verify.
- **What Changes in Production:** Add word-level OCR bounding-box highlighting and confidence thresholds tuned on real council scans.

### 6. Tax / VAT Rules
- **Question:** Should the tool validate specific VAT rates (e.g., 20% standard, 5% reduced, 0% zero-rated, exempt), or only check that captured totals reconcile?
- **Assumption:** No tax rates are computed or assumed; only `subtotal - discount + tax_amount = grand_total` is checked when those components are present.
- **Why:** Mixed-rate, exempt, and reverse-charge supplier invoices would cause false failures if a flat 20% VAT rule were hardcoded.
- **Effect on Implementation:** `financial.py` checks arithmetic reconciliation within currency tolerance and marks missing/unmodeled structures `unverifiable`.
- **What Changes in Production:** Integrate supplier tax-registration checks or line-level tax-code rules if required by council finance policy.

### 7. Data Retention, Privacy, and External LLM Processing
- **Question:** Can invoice text be sent to an external cloud LLM API under the council's data-protection/GDPR policy, or must extraction run on-premise / in an approved UK/EU tenant?
- **Assumption:** Prototype sends extracted text to Google Gemini (with explicit UI and README disclosure), keeps API keys strictly server-side, never logs raw invoice text/PII, never stores original files, and uses synthetic test data only.
- **Why:** Protects privacy while demonstrating AI-assisted extraction within take-home constraints.
- **Effect on Implementation:** `tempfiles.py` deletes uploads in `finally`; `ExtractionProvider` isolates the LLM behind an interface so it can be swapped.
- **What Changes in Production:** Conduct a DPIA, use a council-approved private/regional LLM endpoint (or self-hosted model), and define formal retention/deletion schedules.

### 8. Clerk Corrections and Audit Trail
- **Question:** What audit trail is required when a clerk edits an extracted field (who changed what, when, and why)?
- **Assumption:** `POST /api/invoices/verify` updates the same `RegistryRecord` in place and marks edited fields as `corrected`.
- **Why:** Keeps the prototype data model simple and avoids creating duplicate records for one invoice.
- **Effect on Implementation:** `_apply_corrections` in `main.py` updates the existing record and re-runs validation/duplicates (self-excluded).
- **What Changes in Production:** Add user authentication and an immutable append-only audit log recording user ID, timestamp, old value, new value, and reason.

### 9. Action on a Potential Duplicate
- **Question:** When a `potential` duplicate is flagged, what escalation or override workflow does the council want?
- **Assumption:** Flag `potential` duplicates with matched record IDs, matched fields, and normalization level, and set outcome to `review_required` for human investigation.
- **Why:** False positives can occur with aggressive normalization (`00123` vs. `123`), so a human must decide.
- **Effect on Implementation:** `DuplicatePanel` displays all matches and never collapses `confirmed` and `potential`.
- **What Changes in Production:** Add a clerk resolution reason (e.g., "Confirmed distinct invoice" vs. "Rejected as duplicate") stored in the audit log.

### 10. Approval Workflow and Payment System Integration
- **Question:** How does the council's payment system ingest verified invoices (CSV export, API push, or manual entry), and who has final sign-off?
- **Assumption:** The prototype is strictly a pre-entry verification aid and **never** authorizes or initiates payment.
- **Why:** Explicit safety boundary from the brief.
- **Effect on Implementation:** `checks_passed` always displays: *"This does not approve or authorize payment. A clerk remains responsible for the final decision."*
- **What Changes in Production:** Export verified payloads to the council's ERP/AP staging queue, leaving payment authorization in the existing finance system.

### 11. Volumes and Multi-Page Invoices
- **Question:** What is the daily/monthly invoice volume, and how common are multi-page invoices?
- **Assumption:** Synchronous single-invoice upload up to 10 pages per PDF.
- **Why:** Matches a clerk reviewing one invoice at a time in a ~4–6 hour prototype.
- **Effect on Implementation:** Single-file upload UI with `60s` processing timeout.
- **What Changes in Production:** Add async job queues for batch uploads and multi-page PDF navigation polish.
