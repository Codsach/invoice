# SmartDocs: Sachin

## The problem, in my words
A council accounts team manually retypes supplier invoices (digital PDFs and scanned images) into their payment system. This leads to data-entry errors and already caused a duplicate payment. The tool needs to extract structured invoice fields, run deterministic financial checks, flag potential or confirmed duplicates, and make it obvious to a clerk what looks clean vs. what needs a human look—without ever authorizing or initiating payment.

## Questions I asked (and the answers), and questions I'd still ask
- **Questions asked / resolved from the brief:** Focused on human-in-the-loop review (never payment approval), deterministic `Decimal` checks over AI math, honest uncertainty handling, and free-tier hosting constraints.
- **Questions I'd still ask the council:** Full details are in [docs/QUESTIONS_AND_ASSUMPTIONS.md](file:///c:/MyProjects/invoice/docs/QUESTIONS_AND_ASSUMPTIONS.md), covering accepted file formats/sizes, supported foreign currencies, historical duplicate retention window (AP/ERP integration), missing-invoice-number rules, VAT/GST rate policies, GDPR/DPIA rules for external LLM text processing, and clerk correction audit trails.

## Assumptions I made
- Single-file uploads (PDF, PNG, JPG/JPEG) up to `10 MB`, `10` PDF pages, and `25,000,000` image pixels.
- Explicit currency precision table (`GBP`, `EUR`, `USD`, `CAD`, `AUD`, `NZD`, `CHF`, `INR` at 2 decimals; `JPY`, `KRW` at 0 decimals); ambiguous symbols (`$`, `¥`, bare `₹`) and unsupported currencies are flagged `uncertain`.
- Valid dates (`YYYY-MM-DD`, `DD-MMM-YYYY`, `DD/MM/YYYY`, `DD-MM-YYYY`) normalize to `YYYY-MM-DD`; ambiguous numeric dates assume `DD/MM/YYYY` and flag `uncertain`.
- Hosted demo uses a single-worker in-memory registry (resets on restart/sleep); local dev/tests support SQLite.
- No tax rates are hardcoded; only arithmetic reconciliation of captured fields is checked.

## What I built and how to run it
A Next.js (`frontend/`, TypeScript, Tailwind CSS, `shadcn/ui`) + Python FastAPI (`backend/`, PyMuPDF, Tesseract OCR, Google Gemini + regex fallback, `Decimal` validators, tiered duplicate detector) prototype. See **Setup** below for exact local and hosted run instructions.

## How I checked it works
- **Automated suite (`pytest backend/tests -v`):** 33/33 tests passing (financial math, `INR`/`GBP`/`JPY` precision, date parsing/classification, `source_text` evidence, duplicate tiers/SHA-256, SQLite CRUD, FastAPI lifecycle, and extraction regression Tests A–E).
- **Synthetic E2E runs:** Recorded actual outcomes (including `regex_fallback`, missing fields, duplicates, arithmetic mismatches, corrupt files, and local Tesseract unavailability) in [docs/VERIFICATION_LOG.md](file:///c:/MyProjects/invoice/docs/VERIFICATION_LOG.md).
- **Frontend checks:** `npx tsc --noEmit`, `npm run lint`, and webpack `next build` passed.

## How I used AI tools
Used Antigravity coding assistant to scaffold and iterate on `PRD.md`, `TECHNICAL_PLAN.md`, `TASKS.md`, backend FastAPI modules, Pydantic/TypeScript schemas, `pytest` suites, `shadcn/ui` frontend, Dockerfile, and documentation. All design rules, edge-case fixes, and test results were verified by hand; I take full responsibility for every line submitted.

## What I'd do next with more time
1. Connect `RegistryRepository` to managed Postgres (e.g., Neon/Supabase) synchronized with the council's AP/ERP ledger.
2. Add user authentication and an immutable audit log for clerk corrections and duplicate overrides.
3. Add `[OPTIONAL]` features: Tesseract word-box confidence mapping, bounding-box preview highlighting, and review acknowledgement status.

## Demo
- **Recording:** https://drive.google.com/file/d/1g5pRxHph2N8kIjfpUbhelZtiNh7-bOZ8/view?usp=sharing
- **Live Link:** https://smartdocs-invoice.vercel.app/

---

# SmartDocs Invoice Verification Prototype

A lightweight full-stack prototype that helps a council accounts clerk extract structured data from supplier invoices (PDF, PNG, JPG), run deterministic financial checks, detect potential or confirmed duplicate invoices, and review uncertainty before entering data into a payment system.

> **Important Safety Boundary:** This tool assists human review only. It **never** authorizes or initiates payment. Even when all implemented checks pass, a clerk remains responsible for the final decision.

---

## Tech Stack

- **Frontend (`frontend/`):** Next.js (App Router), TypeScript, Tailwind CSS, `shadcn/ui`
- **Backend (`backend/`):** Python 3.12, FastAPI, Pydantic v2, `Decimal` arithmetic
- **PDF & OCR:** PyMuPDF (`fitz`) for digital PDF text and page rasterization + Tesseract (`pytesseract`) for scanned PDFs/images
- **AI Extraction:** Google Gemini (`google-genai`, `gemini-3.5-flash-lite`) behind a swappable `ExtractionProvider` interface, with a deterministic regex/heuristic fallback (`regex_fallback.py`)
- **Registry Storage:** `RegistryRepository` interface with `InMemoryRegistryRepository` (hosted default) and `SQLiteRegistryRepository` (local dev/tests)

---

## Setup

### 1. Environment Variables
Copy [.env.example](file:///c:/MyProjects/invoice/.env.example) to `.env` in the repository root and set `GEMINI_API_KEY` (without it, or if Gemini is unavailable/rate-limited, the backend automatically falls back to `regex_fallback` and surfaces the reason):

```powershell
Copy-Item .env.example .env
```

Key variables:
- `GEMINI_API_KEY` — server-side Gemini API key (optional; regex fallback activates if unset/unavailable)
- `GEMINI_MODEL` — defaults to `gemini-3.5-flash-lite`
- `REGISTRY_MODE` — `memory` (hosted default) or `sqlite` (local persistence across restarts)
- `ENABLE_REGISTRY_RESET` — `true` to enable `DELETE /api/registry` for testing/demo resets
- `LLM_TIMEOUT_SECONDS` — defaults to `30`
- `FRONTEND_ORIGIN` — allowed CORS origin (e.g. `http://localhost:3000` locally, or your Vercel URL in production)
- `TESSERACT_CMD` — optional path to `tesseract.exe` on Windows if not in `PATH`
- `NEXT_PUBLIC_API_URL` — backend URL for `frontend/` (defaults to `http://127.0.0.1:8000`)

### 2. Run Locally

**Backend (`backend/`):**
```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Run automated tests (`pytest`):
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

**Frontend (`frontend/`):**
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.
*(Note for Windows environments with Application Control blocking native `.node` SWC binaries: use `npm run dev:win`, which runs Next.js with `--webpack` and `@next/swc-wasm-nodejs`.)*

### 3. Hosted Deployment (Render + Vercel)
- **Backend (Render, Docker):** Set Root Directory to `backend` (using [backend/Dockerfile](file:///c:/MyProjects/invoice/backend/Dockerfile)) and a single Uvicorn worker (`--workers 1` so the in-memory registry stays consistent). Set `GEMINI_API_KEY`, `REGISTRY_MODE=memory`, and `FRONTEND_ORIGIN=<your-vercel-url>`.
- **Frontend (Vercel):** Set Root Directory to `frontend` and `NEXT_PUBLIC_API_URL=<your-render-url>`.

---

## Design Choices

1. **Separate `RawInvoiceExtraction` vs. Verified `InvoiceData`:** The AI provider returns an unverified `RawInvoiceExtraction` schema. `backend/services/evidence.py` independently locates each value on a single line of the extracted document text (`source_text`), validates formats, cross-checks against regex heuristics, and constructs `InvoiceData` with `extracted`, `uncertain`, `missing`, or `corrected` states. LLM-reported confidence scores are never used.
2. **Deterministic `Decimal` Financial Checks:** Line-item math (`quantity × unit_price`), subtotal sums, and grand-total reconciliation (`subtotal - discount + tax_amount = grand_total`) run in Python using `Decimal` (`ROUND_HALF_UP`), never an LLM.
3. **Explicit Currency Precision:** Supported currencies are defined in `backend/validators/currencies.py` (2 decimals / `±0.01` for `GBP`, `EUR`, `USD`, `CAD`, `AUD`, `NZD`, `CHF`, `INR`; 0 decimals / `±1` for `JPY`, `KRW`). Explicit `INR` and `Indian Rupee` normalize to `INR`, while ambiguous symbols (`$`, `¥`, bare `₹`) and unsupported currencies are flagged `uncertain` and mark precision-dependent checks `unverifiable`.
4. **Date Normalization & Classification:** Supports `YYYY-MM-DD`, `DD-MMM-YYYY`, `DD/MM/YYYY`, and `DD-MM-YYYY`, normalizing valid dates internally to `YYYY-MM-DD` while retaining `source_text`. Distinguishes valid dates, ambiguous numeric dates (`DD/MM` vs `MM/DD` where both `<= 12`, using an India-oriented `DD/MM/YYYY` assumption and flagging `uncertain`), invalid calendar dates (`FAIL`), and unsupported formats (`WARN`).
5. **Layout-Preserving OCR & Table Extraction:** Uses PyMuPDF (`fitz`) for digital PDFs and `pytesseract.image_to_data` (`--psm 6`) row reconstruction for scanned PDFs/images, with bounded chunked upload reads (`10 MB`), PDF page limits (`10` pages), image pixel limits (`25M` pixels), and per-stage timeouts.
6. **Tiered Duplicate Detection (`confirmed > potential > none_found`):**
   - **Confirmed:** Conservative-normalized `vendor_name` + `invoice_number` + `currency` + `grand_total` all match.
   - **Potential:** Aggressive normalization (stripped punctuation/legal suffixes/invoice prefixes/leading zeros, fuzzy vendor match), differing total/currency on same vendor+number, same vendor+total+date with missing/different number, or **identical `file_sha256`** (always at least `potential`).
   - All non-self records are evaluated and all matches are returned (displayed in the UI as `Matching Record 1`, `Matching Record 2`, etc., hiding internal UUIDs).
7. **In-Place Verification Lifecycle:** `POST /api/invoices/verify` updates the existing `RegistryRecord` in place (marking edited fields `corrected`) and re-runs validation and duplicate detection with self-exclusion.

---

## Assumptions

Full council questions, assumptions, rationale, and production changes are documented in [docs/QUESTIONS_AND_ASSUMPTIONS.md](file:///c:/MyProjects/invoice/docs/QUESTIONS_AND_ASSUMPTIONS.md). Key prototype assumptions:
- **Formats & Limits:** Single-file uploads of PDF, PNG, or JPG/JPEG up to `10 MB`, `10` PDF pages, and `25,000,000` image pixels.
- **Ambiguous Numeric Dates:** Interpreted as `DD/MM/YYYY` and flagged `uncertain` for human review.
- **No Tax-Rate Hardcoding:** Does not validate specific VAT/GST rates (e.g., 20% VAT or 18% GST) because exempt/mixed-rate items vary by supplier; checks only arithmetic reconciliation of captured totals.
- **No Payment Authorization:** Strictly a pre-entry verification aid; never approves or initiates payment.

---

## Known Limits & Verification Status

- **Hosted Registry Resets:** In hosted mode (`REGISTRY_MODE=memory`, single worker), the duplicate-check registry resets on every server restart or idle sleep. Persistent duplicate history requires a database (e.g., managed Postgres).
- **In-Memory Document Preview:** Refreshing or closing the browser tab loses the original document preview (`URL.createObjectURL`).
- **External LLM Privacy:** Extracted invoice text is sent to Google Gemini (disclosed in the UI and here). API keys stay server-side, uploaded temp files are deleted in `finally`, and raw invoice text/PII is never logged.
- **What Was Verified:**
  - `pytest backend/tests -v`: **33/33 deterministic unit, integration, and extraction regression tests passing**.
  - Synthetic E2E runs documented in [docs/VERIFICATION_LOG.md](file:///c:/MyProjects/invoice/docs/VERIFICATION_LOG.md).
  - `frontend/`: `npx tsc --noEmit` and `npm run lint` passed with 0 errors, and `npx next build --webpack` (with `NEXT_TEST_WASM_DIR`) compiled cleanly.
- **What Could Not Be Verified Locally:**
  - **Local Tesseract OCR:** `tesseract` was not installed in local Windows `PATH` during local runs (Docker image [backend/Dockerfile](file:///c:/MyProjects/invoice/backend/Dockerfile) installs `tesseract-ocr`).
  - **Live Gemini Stability:** `gemini-3.5-flash-lite` intermittently returned `503 UNAVAILABLE` during local diagnostics; retries and `regex_fallback` with diagnostic reason reporting handle this gracefully.

---

## Documentation

- [PRD.md](file:///c:/MyProjects/invoice/PRD.md) — Product requirements and scope
- [TECHNICAL_PLAN.md](file:///c:/MyProjects/invoice/TECHNICAL_PLAN.md) — Architecture, schemas, and deterministic rules
- [docs/QUESTIONS_AND_ASSUMPTIONS.md](file:///c:/MyProjects/invoice/docs/QUESTIONS_AND_ASSUMPTIONS.md) — Council questions, assumptions, and production changes
- [docs/VERIFICATION_LOG.md](file:///c:/MyProjects/invoice/docs/VERIFICATION_LOG.md) — Synthetic invoice test runs and actual outcomes

---

## AI Usage Disclosure

- **Tools Used:** Antigravity coding assistant.
- **How It Helped:** Drafting `PRD.md`, `TECHNICAL_PLAN.md`, `TASKS.md`, backend FastAPI modules, Pydantic/TypeScript schemas, `pytest` suites, Next.js + `shadcn/ui` frontend, Dockerfile, synthetic invoice generator, and documentation.
- **Human Verification & Responsibility:** Every design rule (currency precision, `RawInvoiceExtraction` vs. verified `InvoiceData`, date parsing, SHA-256 duplicate behavior, resource limits, privacy disclosures) was reviewed, tested, and verified via deterministic `pytest` tests and synthetic runs. All submitted code and documentation remain Sachin's responsibility.
