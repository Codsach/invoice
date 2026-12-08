# SmartDocs Invoice Verification Prototype — Implementation Checklist

**Target Budget:** ~4–6 hours  
**Priority Rule:** Build and test **locally first**. Complete all **Core** blocks before time-boxed deployment or any **`[OPTIONAL]`** items.

---

## Block 1: Core Schemas & Extraction Pipeline — Local (Est. 1:00)
- [x] Scaffold `backend/` with FastAPI app, `config.py`, and `GET /health`.
- [x] Create `backend/schemas/` (`invoice.py`, `checks.py`, `responses.py`) including separate `RawInvoiceExtraction` / `RawLineItem` (unverified AI output) and `InvoiceData` / `FieldValue` (`Decimal` money fields).
- [x] Create `backend/validators/currencies.py` with explicit ISO 4217 precision table (`GBP`, `EUR`, `USD`, `CAD`, `AUD`, `NZD`, `CHF` = 2 decimals; `JPY`, `KRW` = 0 decimals).
- [x] Implement `backend/services/file_validator.py` (bounded chunked read up to `MAX_UPLOAD_MB`, magic-byte validation, SHA-256) and `tempfiles.py` (`finally` cleanup).
- [x] Implement `backend/services/text_extractor.py` (PyMuPDF digital text with `MAX_PDF_PAGES` cap + pixel-bounded `MAX_IMAGE_PIXELS` Tesseract OCR with `OCR_TIMEOUT_SECONDS`).
- [x] Implement `backend/services/extraction_provider.py` (`ExtractionProvider` ABC + `GeminiExtractionProvider` only, with `LLM_TIMEOUT_SECONDS`, server-side API key, no sensitive logging) + `regex_fallback.py`.
- [x] Implement `backend/services/evidence.py` (independently verify `source_text` against `raw_text`, validate formats, cross-check LLM vs. regex, and construct wrapped `InvoiceData`).

## Block 2: Deterministic Financial Validation + Tests — Local (Est. 0:45)
- [x] Implement `backend/validators/financial.py` (`Decimal` `ROUND_HALF_UP`, currency-specific tolerance, line-item math, subtotal, total reconciliation, date/numeric/currency checks, `unverifiable` handling).
- [x] Write `backend/tests/test_financial.py` and `backend/tests/test_evidence.py` and verify all pass locally via `pytest`.

## Block 3: Registry, Duplicate Detection & API Lifecycle + Tests — Local (Est. 0:45)
- [x] Implement `backend/storage/` (`registry_base.py`, `registry_memory.py`, `registry_sqlite.py`).
- [x] Implement `backend/duplicate_detection/` (`normalize.py` conservative + aggressive, `matcher.py` with priority `confirmed > potential > none_found`, returning **all** matching records, self-exclusion, and identical `file_sha256` always yielding at least `potential`).
- [x] Wire `POST /api/invoices/process` (with overall processing timeout), `POST /api/invoices/verify`, `DELETE /api/registry`, and plain-language `{ code, message }` error handlers in `backend/main.py`.
- [x] Write `backend/tests/test_duplicates.py` and `backend/tests/test_api_lifecycle.py` and verify all pass locally via `pytest`.

## Block 4: Simple Frontend Workspace — Local (Est. 1:00)
- [x] Scaffold `frontend/` with Next.js App Router + TypeScript + Tailwind + `shadcn/ui` (`components.json`) and add required primitives (`button`, `card`, `badge`, `input`, `table`, `alert`, `label`) in `frontend/src/components/ui/`.
- [x] Define `frontend/src/types/invoice.ts`, `frontend/src/lib/api.ts`, and `frontend/src/hooks/useInvoiceProcessing.ts`.
- [x] Implement the core workflow directly in `frontend/src/app/page.tsx` (upload + privacy/reset notices, `"Waking the server…"` `/health` state, `URL.createObjectURL` preview with cleanup, outcome banner with non-authorization disclaimer, editable fields & line items with state badges + `source_text`, financial checks, duplicate matches, error state) before splitting into extra components.

## Block 5: Local E2E, Synthetic Test Invoices & Verification Log (Est. 0:30)
- [x] Generate 5–7 **synthetic** test invoices (clean PDF, low-quality scan, missing fields, identical/formatted duplicate, arithmetic error, corrupt/unsupported file, `JPY` or unmodeled fee).
- [x] Run each invoice locally end-to-end against `backend/` + `frontend/`, fix any real bugs discovered, and record actual outcomes in `docs/VERIFICATION_LOG.md`.

## Block 6: Time-Boxed Deployment (Est. 0:30, Hard Cap 0:45)
- [ ] Add `backend/Dockerfile` (`python:3.11-slim` + `tesseract-ocr` + single Uvicorn worker `--workers 1`) and verify local Docker build/run.
- [ ] Deploy `backend/` (Render or HF Spaces) and `frontend/` (Vercel); if >45 min, stop and use the fallback ladder (local demo + recording).

## Block 7: Documentation & Demo (Est. 0:45)
- [ ] Write `docs/QUESTIONS_AND_ASSUMPTIONS.md` (covering all council questions, assumptions, and production changes).
- [ ] Write `README.md` (setup, `.env.example`, design choices, currency precision limits, hosted registry reset disclosure, external LLM privacy disclosure, AI usage statement).
- [ ] Record 3–5 minute demo video (upload, extraction, duplicate check, financial validation, correction & human review) and run final `pytest` + build checks.

---

## `[OPTIONAL]` Post-Core Enhancements (Only If Time Remains)
- [ ] `FR-OPT-1`: Automatic Tesseract word-box confidence mapping to individual fields (`ocr_confidence`).
- [ ] `FR-OPT-2`: Review acknowledgement endpoint (`POST /api/invoices/{id}/acknowledge`) and `reviewed` UI control.
- [ ] `FR-OPT-3`: Managed Postgres `RegistryRepository` implementation.
- [ ] `FR-OPT-4`: Bounding-box highlighting on original document preview.
- [ ] `FR-OPT-5`: `GET /api/invoices` registry inspection endpoint.
- [ ] `FR-OPT-6`: Multi-page PDF navigation polish.
