# SmartDocs Invoice Verification Prototype

A lightweight full-stack prototype that helps a council accounts clerk extract structured data from supplier invoices (PDF, PNG, JPG), run deterministic financial checks, detect potential or confirmed duplicate invoices, and inspect uncertainty before entering data into a payment system.

> **Important Safety Boundary:** This tool assists human review only. It **never** authorizes or initiates payment. Even when all implemented checks pass, a clerk remains responsible for the final decision.

---

## Tech Stack

- **Frontend (`frontend/`):** Next.js (App Router), TypeScript, Tailwind CSS, `shadcn/ui`
- **Backend (`backend/`):** Python 3.12, FastAPI, Pydantic v2, `Decimal` arithmetic
- **PDF & OCR:** PyMuPDF (`fitz`) for digital PDF text and page rasterization + Tesseract (`pytesseract`) for scanned PDFs/images
- **AI Extraction:** Google Gemini (`google-genai`) behind a swappable `ExtractionProvider` interface, with a deterministic regex/heuristic fallback (`regex_fallback.py`)
- **Registry Storage:** `RegistryRepository` interface with `InMemoryRegistryRepository` (hosted default) and `SQLiteRegistryRepository` (local dev/tests)

---

## Local Setup

### 1. Environment Variables
Copy [.env.example](file:///c:/MyProjects/invoice/.env.example) to `.env` in the repository root and set `GEMINI_API_KEY` if you want LLM extraction enabled (without it, the backend automatically uses `regex_fallback` and flags fields as `uncertain`):

```powershell
Copy-Item .env.example .env
```

Key variables:
- `GEMINI_API_KEY` — server-side Gemini API key (optional; regex fallback activates if unset/unavailable)
- `REGISTRY_MODE` — `memory` or `sqlite` (set `sqlite` in `.env` for local persistence across restarts)
- `ENABLE_REGISTRY_RESET` — `true` to allow `DELETE /api/registry` during testing
- `TESSERACT_CMD` — optional path to `tesseract.exe` on Windows if not in `PATH`
- `NEXT_PUBLIC_API_URL` — backend URL for `frontend/` (defaults to `http://127.0.0.1:8000`)

### 2. Run the Backend (`backend/`)
```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Run automated tests (`pytest`):
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

### 3. Run the Frontend (`frontend/`)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.

---

## Key Design Choices

1. **Separate `RawInvoiceExtraction` vs. Verified `InvoiceData`:** The LLM returns an unverified `RawInvoiceExtraction` schema. `backend/services/evidence.py` independently locates each value in the extracted document text (`source_text`), validates formats, cross-checks against regex heuristics, and constructs `InvoiceData` with `extracted`, `uncertain`, `missing`, or `corrected` states. LLM-reported confidence scores are never used.
2. **Deterministic `Decimal` Financial Checks:** Line-item math (`quantity × unit_price`), subtotal sums, and grand-total reconciliation (`subtotal - discount + tax_amount = grand_total`) run in Python using `Decimal` (`ROUND_HALF_UP`), never an LLM.
3. **Explicit Currency Precision:** Supported currencies are defined explicitly in `backend/validators/currencies.py` (2 decimals / `±0.01` for `GBP`, `EUR`, `USD`, `CAD`, `AUD`, `NZD`, `CHF`; 0 decimals / `±1` for `JPY`, `KRW`). Ambiguous symbols (`$`, `¥`) and unsupported currencies are flagged for human review and precision-dependent checks are marked `unverifiable`.
4. **Tiered Duplicate Detection (`confirmed > potential > none_found`):**
   - **Confirmed:** Conservative-normalized `vendor_name` + `invoice_number` + `currency` + `grand_total` all match.
   - **Potential:** Aggressive normalization (stripped punctuation/legal suffixes/invoice prefixes/leading zeros, fuzzy vendor match), differing total/currency on same vendor+number, same vendor+total+date with missing/different number, or **identical `file_sha256`** (always at least `potential`).
   - Every non-self record is evaluated and all matches are returned.
5. **In-Place Verification Lifecycle:** `POST /api/invoices/verify` updates the existing `RegistryRecord` in place (marking edited fields `corrected`) and re-runs validation and duplicate detection with self-exclusion.

---

## Privacy & External LLM Disclosure

- **External AI Processing:** Extracted invoice text is sent to Google Gemini for structured field extraction (disclosed in the UI and here).
- **Server-Side Keys:** `GEMINI_API_KEY` is kept strictly on the FastAPI backend and never exposed to the browser.
- **Zero Document Retention:** Uploaded files are written to a scoped temporary file for processing and deleted unconditionally in a `finally` block. Original documents are never stored in the registry; the browser holds an in-memory `objectUrl` preview that is revoked on reset/unmount.
- **No Sensitive Logging:** Server logs record only request ID, extraction mode, and outcome—never raw invoice text or extracted PII/amounts.
- **Synthetic Test Data Only:** All test fixtures and verification runs use synthetic invoices.

---

## Known Limits & What Was / Was Not Verified

- **Hosted Registry Resets:** In hosted mode (`REGISTRY_MODE=memory`, single worker), the duplicate-check registry resets on every server restart or idle sleep. Persistent duplicate history requires a database (see Next Steps).
- **In-Memory Preview:** Refreshing or closing the browser tab loses the original document preview.
- **What Was Verified:**
  - `pytest backend/tests -v`: **22/22 deterministic unit and integration tests passing** (financial math, `GBP`/`JPY` precision, `source_text` evidence, duplicate tiers/SHA-256, SQLite CRUD, FastAPI lifecycle).
  - 7 synthetic invoices executed end-to-end against FastAPI in `regex_fallback` mode (documented with actual outcomes in [docs/VERIFICATION_LOG.md](file:///c:/MyProjects/invoice/docs/VERIFICATION_LOG.md)).
  - `frontend/`: `npx tsc --noEmit` and `npm run lint` passed with 0 errors.
- **What Could Not Be Verified Locally:**
  - **Local Tesseract OCR:** `tesseract` was not installed in local Windows `PATH`, so `02_scanned_low_quality.png` returned `500 OCR_UNAVAILABLE` as expected.
  - **Live Gemini API:** `GEMINI_API_KEY` was not configured locally, so live Gemini extraction was not called (tested via mocked `ExtractionProvider` and `regex_fallback`).
  - **Local `next build`:** Blocked on this Windows machine by a local Windows Application Control policy on `@next/swc-win32-x64-msvc/next-swc.win32-x64-msvc.node`.

---

## Documentation

- [PRD.md](file:///c:/MyProjects/invoice/PRD.md) — Product requirements and scope
- [TECHNICAL_PLAN.md](file:///c:/MyProjects/invoice/TECHNICAL_PLAN.md) — Architecture, schemas, and deterministic rules
- [docs/QUESTIONS_AND_ASSUMPTIONS.md](file:///c:/MyProjects/invoice/docs/QUESTIONS_AND_ASSUMPTIONS.md) — Council questions, assumptions, and production changes
- [docs/VERIFICATION_LOG.md](file:///c:/MyProjects/invoice/docs/VERIFICATION_LOG.md) — 7 synthetic invoice test runs and actual outcomes

---

## Next Steps (Production Roadmap)

1. Connect `RegistryRepository` to a managed Postgres database (e.g., Neon/Supabase) synchronized with the council's AP/ERP ledger.
2. Add user authentication and an immutable audit log for clerk corrections and duplicate overrides.
3. Evaluate a UK/EU-hosted or on-premise LLM endpoint under a council DPIA.
4. Add `[OPTIONAL]` enhancements: Tesseract word-box confidence mapping, bounding-box preview highlighting, and review acknowledgement status.

---

## AI Usage Disclosure

- **Tools Used:** Antigravity coding assistant.
- **How It Helped:** Drafting `PRD.md`, `TECHNICAL_PLAN.md`, `TASKS.md`, backend FastAPI modules, Pydantic/TypeScript schemas, `pytest` suites, Next.js + `shadcn/ui` frontend, synthetic invoice generator, and documentation.
- **Human Verification & Responsibility:** Every design rule (currency precision, `RawInvoiceExtraction` vs. verified `InvoiceData`, SHA-256 duplicate behavior, resource limits, privacy disclosures) was reviewed, adjusted, and verified via deterministic `pytest` tests and synthetic end-to-end runs. All submitted code and documentation remain Sachin's responsibility.
