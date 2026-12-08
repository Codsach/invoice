# SmartDocs Invoice Verification Prototype — Product Requirements Document (PRD)

**Document Status:** Revised Draft for Review  
**Target Timeline:** ~4–6 hours (Take-Home Assessment)  
**Tech Stack:** Next.js (App Router, TypeScript, Tailwind CSS, shadcn/ui) in `frontend/` + Python (FastAPI, Pydantic) in `backend/`

---

## 0. Source Notes, Ambiguities & Resolved Conflicts

> [!NOTE]
> The separate original SmartDocs challenge document was not attached in this workspace; this PRD derives the baseline challenge requirements from the explicit challenge summary in **Project Brief v3** (Sections 1, 2, 19, and 21) as the source of truth. Any details not explicitly specified are documented below as assumptions rather than invented requirements.

### Identified Ambiguities & Conflicts

1. **Hosted Persistence vs. Reliable Duplicate Detection:** Free-tier Docker hosts (e.g., Render) use ephemeral filesystems and sleep when idle, meaning local files do not survive restarts.
   - _Resolution:_ Default hosted mode uses a single-worker in-memory registry (explicitly disclosed in UI and README); local development and testing use SQLite. Managed Postgres is strictly `[OPTIONAL]`.
2. **Free-Tier LLM Limits vs. Always-Available Extraction:** Free LLM APIs may hit rate limits or experience outages.
   - _Resolution:_ Use a swappable `ExtractionProvider` interface with a deterministic regex/heuristic fallback that flags fallback-extracted fields as `uncertain` and triggers human review.
3. **"Safe to Approve" vs. No Payment Authorization:** The challenge asks to help a clerk tell what is safe to approve vs. needs a human look, while the brief mandates never authorizing payment.
   - _Resolution:_ Frame outcomes as **"Checks passed"** (with an explicit disclaimer that a human remains responsible for payment approval) vs. **"Human review required"**. Never use "Approve Payment" or payment-initiation controls.
4. **Incomplete Financial Model vs. Real-World Invoices:** Invoices may include shipping, fees, or multiple tax lines not modeled in `{subtotal, tax_amount, discount, grand_total}`.
   - _Resolution:_ If required components are missing or unmodeled charges appear, mark total reconciliation as `unverifiable` ("cannot be verified") and require human review rather than falsely passing or falsely claiming the invoice math is wrong.
5. **Scope Prioritization for 4–6 Hour Deadline:** Advanced OCR confidence-to-field mapping, bounding-box highlighting, managed Postgres, multi-page PDF navigation polish, and the review acknowledgement feature add complexity without being required for the core verification loop.
   - _Resolution:_ Keep basic OCR, LLM extraction + regex fallback, `source_text` evidence, deterministic validation, duplicate detection, field correction, and human review as **Core**. Defer the rest to `[OPTIONAL]`.

---

## 1. Problem Statement and Business Context

A local council accounts team currently retypes supplier invoices (received as digital PDFs and scanned images) into their payment system. Manual retyping introduces data-entry errors, and at least one invoice has already been paid twice.

The council needs a lightweight prototype that:

- Reads an uploaded invoice (PDF or image) and extracts structured fields.
- Runs deterministic financial checks and duplicate detection.
- Clearly surfaces what looks clean vs. what requires a human clerk's attention.

**Core Priorities:**

1. Reliable duplicate detection (prevent double payment).
2. Honest handling of uncertainty and missing data (prevent silently wrong data).
3. Deterministic financial checks (never rely on an LLM for arithmetic).
4. Human-in-the-loop final decision (the tool never authorizes or initiates payment).

---

## 2. Target User and Their Workflow

**Target User:** Council Accounts Clerk (non-technical or semi-technical administrative staff processing supplier invoices).

**Current Pain Points:**

- Slow, error-prone manual retyping from PDFs and scans.
- Difficulty spotting subtle duplicates (e.g., re-uploaded files, slightly different invoice number formatting like `INV-001` vs. `INV001`).
- No automated arithmetic cross-check before entering totals into the payment system.

**Target Workflow:**

1. Clerk receives an invoice file (PDF, PNG, or JPG).
2. Clerk uploads the invoice into the SmartDocs web tool.
3. Clerk views the original invoice side-by-side with extracted fields, `source_text` evidence, uncertainty flags, financial check results, and duplicate warnings.
4. Clerk corrects any misread or missing fields and re-runs verification.
5. Clerk sees the updated outcome (`Checks passed` or `Human review required`), inspects any remaining flags, and manually proceeds in the council's payment system.

---

## 3. Core User Journey (Upload to Verification)

```
[Idle / Upload] ──(upload PDF/PNG/JPG)──▶ [Processing / "Waking server..."]
                                                │
                 ┌──────────────────────────────┴──────────────────────────────┐
                 ▼                                                             ▼
         [Error State]                                              [Results View]
  (corrupt, empty, unsupported,                              - Side-by-side original preview
   too large, extraction failed)                             - Extracted fields + state badges
                                                             - Financial checks panel
                                                             - Duplicate detection panel
                                                             - Overall outcome banner
                                                                   │
                                                    (clerk edits fields & clicks Re-verify)
                                                                   │
                                                                   ▼
                                                       [Updated Results View]
                                                    (same invoice ID updated;
                                                     checks & duplicate status refreshed)
```

---

## 4. Functional Requirements

### Mandatory (Core — 4–6 Hour Priority)

- **FR-1 Document Upload:** Accept single-file upload of PDF, PNG, and JPG/JPEG invoices via drag-and-drop or file picker. Validate file type (by content/magic bytes, not extension alone) and maximum file size.
- **FR-2 Text & Basic OCR Extraction:** Extract text from digital PDFs (`pdfplumber` or PyMuPDF). If no usable text is present (scanned PDF or image), rasterize and run local Tesseract OCR (`pytesseract`) to extract raw text.
- **FR-3 Structured Field Extraction:** Extract invoice fields via a single LLM call returning Pydantic-validated JSON behind a swappable `ExtractionProvider` interface, with a deterministic regex/heuristic fallback if the LLM fails or is unavailable.
- **FR-4 Source-Text Evidence & Uncertainty Tagging:** Attach `source_text` evidence (mandatory where a value is extracted) and assign each field one of four states: `extracted`, `uncertain`, `missing`, or `corrected`. Never use LLM-reported confidence scores as evidence.
- **FR-5 Original Document Preview:** Display the uploaded document side-by-side with extracted data in the browser using an in-memory `URL.createObjectURL(file)` (`<img>` for images, `<iframe>`/`<object>` for PDFs). Revoke URL on reset/unmount.
- **FR-6 Field Correction & Re-Verification:** Allow the clerk to edit any extracted field (including line items) and submit corrections (`POST /api/invoices/verify`), updating the **same** registry record, recomputing normalized keys, and re-running validation and duplicate checks.
- **FR-7 Financial Validation:** Run deterministic `Decimal` checks on line totals, subtotal, and grand total reconciliation using currency-specific precision, plus date and numeric validity checks.
- **FR-8 Duplicate Detection & Registry Lifecycle:** Store extracted metadata, SHA-256 file hash, and normalized keys in a `RegistryRepository` (in-memory for hosted demo, SQLite for local dev/tests). Check for confirmed and potential duplicates (excluding self). Support resetting the registry for testing.
- **FR-9 Health / Cold-Start Handling:** Provide `GET /health` so the frontend can wake a sleeping free-tier backend and display a clear "Waking the server…" state.

### Optional (`[OPTIONAL]` — Deferred Until Core Is Complete)

- **FR-OPT-1:** Automatic Tesseract word-box confidence mapping to individual extracted fields (`ocr_confidence`).
- **FR-OPT-2:** Review acknowledgement endpoint and UI control (`POST /api/invoices/{id}/acknowledge` setting status `reviewed`).
- **FR-OPT-3:** Managed Postgres implementation of `RegistryRepository` (e.g., Neon/Supabase) for persistent hosted duplicate history.
- **FR-OPT-4:** Bounding-box highlighting on the original document preview.
- **FR-OPT-5:** `GET /api/invoices` endpoint to list registry entries for demo/debugging.
- **FR-OPT-6:** Multi-page PDF navigation polish.

---

## 5. Non-Functional Requirements

- **NFR-1 Financial Precision:** All monetary arithmetic must use Python `Decimal` (never binary floats). Money is serialized over JSON as strings (or minor units) and validated against explicit per-currency decimal precisions.
- **NFR-2 Privacy, Zero Document Retention & External LLM Processing:**
  - **External LLM Disclosure:** Clearly disclose in the UI and `README.md` that extracted invoice text is sent to the configured external LLM provider during processing.
  - **Server-Side Keys:** Keep all LLM API keys strictly server-side (environment variables on the FastAPI backend; never exposed to the browser).
  - **Zero Document Retention:** Original uploaded files are written to a temporary file only for processing and deleted in a `finally` block. The registry stores only extracted fields, normalized keys, and `file_sha256`.
  - **No Sensitive Logging:** Avoid logging raw invoice text, PII, or full extracted invoice payloads in server logs.
  - **Synthetic Test Data Only:** Use only synthetic invoices for testing, demos, and verification logs—never real personal or council data.
- **NFR-3 Accessibility & Clarity:** Status indicators must never rely on colour alone (always pair with text labels/icons). Error messages must be plain-language.
- **NFR-4 Performance & Free-Tier Compatibility:** Backend runs as a single worker in hosted mode (to keep the in-memory registry consistent). Processing should handle typical 1–5 page invoices within standard free-tier request timeouts.
- **NFR-5 Maintainability & Scope:** Implementation must be achievable in ~4–6 hours, with automated `pytest` coverage for all deterministic logic (normalization, duplicate tiers, financial math, evidence states).
- **NFR-6 Honesty:** Never fabricate confidence scores, test results, or persistence guarantees. Disclose hosted registry reset behavior clearly.

---

## 6. Invoice Fields to Extract

Every field uses a wrapper `{ value, state, source_text, reason }` (with `ocr_confidence` omitted/`null` in Core; `[OPTIONAL]` in FR-OPT-1).

| Field            | Type              | Required for Clean Pass?                     | Notes                                                                                                                                                                                                            |
| ---------------- | ----------------- | -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `vendor_name`    | `string \| null`  | Yes                                          | Supplier/vendor name                                                                                                                                                                                             |
| `invoice_number` | `string \| null`  | Yes                                          | Missing number prevents confirmed duplicate match and triggers review                                                                                                                                            |
| `invoice_date`   | `date \| null`    | Yes                                          | Validated for format and plausible year                                                                                                                                                                          |
| `due_date`       | `date \| null`    | No                                           | If present, must not be before `invoice_date`                                                                                                                                                                    |
| `po_number`      | `string \| null`  | No                                           | Purchase order reference if present                                                                                                                                                                              |
| `currency`       | `string \| null`  | Yes                                          | ISO 4217 code from supported precision table (see Section 8). Map symbols only when unambiguous (e.g., `£` → `GBP`, `€` → `EUR`; bare `$` → `uncertain`). Unsupported/unknown currencies are flagged for review. |
| `line_items`     | `LineItem[]`      | No (if absent, subtotal/total still checked) | Each item: `description`, `quantity`, `unit_price`, `line_total`                                                                                                                                                 |
| `subtotal`       | `Decimal \| null` | Conditional                                  | Required if line items exist or for total reconciliation                                                                                                                                                         |
| `tax_amount`     | `Decimal \| null` | No                                           | VAT/GST/sales tax if present                                                                                                                                                                                     |
| `discount`       | `Decimal \| null` | No                                           | Discount amount if present                                                                                                                                                                                       |
| `grand_total`    | `Decimal \| null` | Yes                                          | Total amount payable                                                                                                                                                                                             |

**Field States (Core):**

- `extracted`: Located in `source_text` (exact or normalized match, e.g., number/date formatting) and passes its format check.
- `uncertain`: Not located in `source_text`, fails format check, unsupported/ambiguous currency, or LLM vs. regex/heuristic results disagree. _(In `[OPTIONAL]` FR-OPT-1, low matched OCR word-box confidence also triggers `uncertain`.)_
- `missing`: No value found.
- `corrected`: Modified by the clerk during review.

---

## 7. Duplicate Detection Requirements

Duplicate checks run against all **other** records in the registry (`record.id != current_id`).

### 7.1 Normalization Levels

- **Conservative (can confirm a duplicate):**
  - `vendor_name`: Unicode NFKC, trim, case-fold, collapse internal whitespace.
  - `invoice_number`: Unicode NFKC, trim, case-fold, collapse whitespace.
  - `grand_total`: Exact `Decimal` match quantized to the supported currency's decimal precision.
  - `currency`: Exact ISO 4217 code match.
- **Aggressive (potential duplicates only — never confirms):**
  - `vendor_name`: Strip punctuation and common legal suffixes (`ltd`, `limited`, `inc`, `llc`, `pvt`, `plc`, etc.); allow small edit distance.
  - `invoice_number`: Strip separators (`-`, `/`, spaces), leading `INV`/`INVOICE`-style prefixes, and leading zeros.
  - `grand_total`: Match within rounding tolerance (1 minor unit for the currency).

### 7.2 Duplicate Tiers (Never Collapsed)

1. **Confirmed matching identifiers (`confirmed`):** Conservative-normalized `vendor_name` + `invoice_number` + `currency` + `grand_total` all match an existing record.
2. **Potential duplicate — investigate (`potential`):** Any of:
   - Aggressive match on `vendor_name` + `invoice_number`.
   - Same `vendor_name` + `invoice_number` with a different `grand_total`.
   - Same `vendor_name` + `grand_total` + `invoice_date` with a missing or different `invoice_number`.
   - Identical `file_sha256` with differing extracted values.
3. **No duplicate found within the records available to this prototype (`none_found`):** Never worded as "unique".

Each match returns the matched record's `id`/summary, which fields matched, and at which normalization level (`conservative` or `aggressive`).

### 7.3 Registry Lifecycle Rules

- Successful `POST /api/invoices/process` runs duplicate detection **before** inserting the new record.
- Failed processing (`processing_failed`) is **never** inserted into the registry.
- Re-uploading the same invoice creates a new record (new `id`) and flags it against the earlier record; `file_sha256` distinguishes an identical file re-upload from a different scan/format of the same invoice.
- `POST /api/invoices/verify` updates the **same** record in place and re-runs checks (excluding self).

---

## 8. Financial Validation Requirements

All checks run deterministically in Python using `Decimal` with half-up rounding (`ROUND_HALF_UP`). No tax rates are computed or assumed.

### Supported Currency Precision

Do **not** assume all currencies use two decimal places. Supported currencies and their minor-unit precisions are defined explicitly:

- **2 decimal places (tolerance `±0.01`):** `GBP`, `EUR`, `USD`, `CAD`, `AUD`, `NZD`, `CHF`
- **0 decimal places (tolerance `±1`):** `JPY`, `KRW`
- **Unsupported / missing / ambiguous currencies** (e.g., bare `$` without country context, or currencies outside the supported table): flagged as `uncertain` / unsupported currency and force **`review_required`** (precision-dependent rounding/reconciliation checks are marked `unverifiable` rather than guessing decimal places).

**Check States:** `pass`, `warn`, `fail`, `unverifiable` ("cannot be verified").

| Check                                                                       | Condition to Run                                                                                                         | Behavior if Not Runnable                                                         |
| --------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------- |
| **Line total** (`quantity × unit_price = line_total`)                       | Supported currency + `quantity`, `unit_price`, and `line_total` all present                                              | `unverifiable` for that line                                                     |
| **Subtotal** (`sum(line_totals) = subtotal`)                                | Supported currency + `subtotal` present and all `line_total`s present                                                    | `unverifiable`                                                                   |
| **Total reconciliation** (`subtotal - discount + tax_amount = grand_total`) | Supported currency + `subtotal`, `grand_total`, and relevant components present **and** no unmodeled structure indicated | `unverifiable` ("Total could not be fully verified")                             |
| **Required fields**                                                         | Always                                                                                                                   | `fail` listing missing required fields                                           |
| **Currency validity**                                                       | Always                                                                                                                   | `warn`/`fail` if currency is missing, ambiguous, or unsupported                  |
| **Date validity**                                                           | Dates present                                                                                                            | `warn`/`fail` on invalid format, `due_date < invoice_date`, or implausible years |
| **Numeric validity**                                                        | Numeric values present                                                                                                   | `fail` on non-numeric or unexpected negative values                              |

**Critical Rules:**

- A reconciliation mismatch must be phrased as _"does not reconcile using the captured fields"_, not _"the invoice is wrong"_.
- Any `fail`, `warn`, or `unverifiable` check forces the overall outcome to **Human review required**.

---

## 9. Human-Review Requirements

**Three Overall Outcomes:**

1. **`checks_passed`:** All implemented checks pass, no missing/uncertain required fields, supported currency, and no confirmed/potential duplicates. **Must always display:** _"This does not approve or authorize payment. A clerk remains responsible for the final decision."_
2. **`review_required` (Human review required):** Triggered by any missing required field, `uncertain` field, unsupported currency, financial `fail`/`warn`/`unverifiable`, or `confirmed`/`potential` duplicate.
3. **`processing_failed` (Processing failed):** Document could not be reliably processed.

**Review Capabilities (Core):**

- Side-by-side view of original document and extracted fields with `source_text` evidence.
- Inline editing of fields and line items with immediate `corrected` state tracking on re-verify (`POST /api/invoices/verify`).
- _(Deferred `[OPTIONAL]` FR-OPT-2: Explicit `Mark as reviewed` acknowledgement button and `reviewed` status.)_

---

## 10. Error and Edge-Case Handling

All API errors return a consistent JSON shape `{ "code": "...", "message": "..." }` with plain-language user messages:

- **Unsupported file type** (checked via file content/magic bytes, not just filename).
- **Empty file** (0 bytes) or **file too large** (exceeds configured MB limit).
- **Corrupt / unreadable PDF or image** (fails to open or rasterize).
- **Empty text after OCR** (blank page or completely illegible scan → `processing_failed`, not registered).
- **LLM provider failure / rate limit** → automatic fallback to regex/heuristic extraction with notice banner and `uncertain` field states.
- **Cold-start backend** → frontend polls `GET /health` on load and shows _"Waking the server…"_ instead of failing silently.
- **Page refresh** → preview `objectUrl` is lost (documented limitation; re-checking requires re-upload).

---

## 11. Questions and Assumptions

The deliverable `docs/QUESTIONS_AND_ASSUMPTIONS.md` will document questions for the council and our prototype assumptions across:

1. **File formats & sizes:** Assume PDF, PNG, JPG up to 10 MB; production would clarify average/max sizes and multi-page TIFFs.
2. **Currencies & regional formats:** Prototype supports an explicit currency precision table (`GBP`, `EUR`, `USD`, `CAD`, `AUD`, `NZD`, `CHF` at 2 decimals; `JPY`, `KRW` at 0 decimals) and flags unsupported or ambiguous symbols (`$`) for human review. Date formats assume DD/MM/YYYY preference when ambiguous (UK council context) or flag `uncertain`.
3. **Historical records for duplicates:** Hosted prototype only checks the current session's in-memory registry; production requires integration with the council's AP/ERP ledger.
4. **Missing invoice numbers:** Cannot confirm duplicate; falls back to potential duplicate heuristics and forces review.
5. **OCR & uncertainty handling:** Core uses Tesseract for raw text extraction on scans/images and relies on `source_text` matching, format checks, and LLM-vs-regex agreement to flag `uncertain` fields. Word-level OCR confidence mapping is deferred (`[OPTIONAL]`).
6. **Tax rules:** Prototype does not validate tax rates (e.g., 20% VAT) because exempt/zero-rated/mixed-rate items vary by supplier.
7. **Retention, privacy & external LLM:** Prototype never stores original documents, avoids logging sensitive invoice contents, keeps API keys server-side, and discloses that invoice text is sent to an external LLM provider. Production must align with council data-protection/GDPR obligations (or use a self-hosted/council-approved model).
8. **Mandatory fields & clerk audit trail:** Prototype requires vendor, invoice number, invoice date, currency, and grand total, and updates records in place; production needs immutable audit logs of clerk edits.
9. **Action on potential duplicate & payment integration:** Prototype flags and pauses for human judgement; no automatic rejection or ERP push.
10. **Volumes & multi-page invoices:** Prototype targets single-invoice upload; batch/email ingestion is out of scope.

---

## 12. Acceptance Criteria for Major Features

| Feature                      | Acceptance Criteria                                                                                                                                                                                                                                                                                                                             |
| ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Upload & Extraction**      | Uploading a valid digital PDF, scanned PDF, or PNG/JPG returns `id`, structured `Invoice` fields with `state` and `source_text`, and cleans up the temp file. Invalid/corrupt/empty files return `{ code, message }` and are not registered.                                                                                                    |
| **LLM Fallback**             | When the LLM provider fails or is disabled, regex/heuristic fallback extracts available fields, marks them `uncertain`, shows a fallback notice, and never crashes.                                                                                                                                                                             |
| **Privacy & LLM Disclosure** | UI and `README.md` disclose external LLM text processing; no LLM API keys appear in frontend code/bundles; server logs do not dump raw invoice text or extracted PII; test suite uses synthetic invoices only.                                                                                                                                  |
| **Document Preview**         | Uploaded image or PDF renders immediately in the browser via `objectUrl` alongside the extracted fields, and revokes the URL on reset/unmount.                                                                                                                                                                                                  |
| **Financial Validation**     | `pytest` verifies line-item math, subtotal sum, grand total reconciliation, currency-specific precision/tolerance (e.g., 2-decimal `GBP` vs. 0-decimal `JPY`), `Decimal` precision, date checks, and `unverifiable` handling when components are missing or currency is unsupported. Any `fail`/`warn`/`unverifiable` forces `review_required`. |
| **Duplicate Detection**      | Uploading an identical or slightly formatted duplicate flags `confirmed` or `potential` with matched `id`, fields, and normalization level. Self-exclusion holds on `POST /verify`. Missing invoice number never yields `confirmed`.                                                                                                            |
| **Correction & Re-Verify**   | Editing a field and calling `POST /api/invoices/verify` updates the same `id`, sets edited fields to `corrected`, recomputes keys, and updates checks/outcome without creating a duplicate record.                                                                                                                                              |
| **Human Review & Safety**    | `checks_passed` always displays the non-authorization disclaimer. No UI element implies payment approval.                                                                                                                                                                                                                                       |
| **Verification & Docs**      | `VERIFICATION_LOG.md` records 5–7 real synthetic test runs (including messy/duplicate/corrupt cases) with actual results and manual checks. `README.md` documents setup, hosted reset limits, external LLM disclosure, and AI usage.                                                                                                            |

---

## 13. Explicitly Out-of-Scope Features

- User authentication, roles, or multi-tenant permissions.
- Admin/analytics dashboards or reporting charts.
- Direct integration with any council ERP, accounting, or payment system.
- Payment authorization, scheduling, or initiation.
- Batch/ZIP uploads or automated email/folder ingestion.
- Custom OCR model training or tax-rate lookup tables.
- Persistent document/blob storage of original invoice files.
