# SmartDocs Invoice Verification Prototype — Technical Implementation Plan

**Status:** Draft for Review  
**Target Timeline:** ~4–6 hours  
**Stack:** Next.js (App Router, TypeScript, Tailwind CSS, shadcn/ui) in `frontend/` + Python (FastAPI, Pydantic v2) in `backend/`  
**Source of Truth:** [PRD.md](file:///c:/MyProjects/invoice/PRD.md)

---

## 1. System Architecture and Data Flow

The system is a two-tier web application with a stateless Next.js frontend and a single-worker FastAPI backend. Original documents stay in browser memory (`objectUrl`) for preview and are deleted from the backend immediately after extraction.

```
┌─────────────────────────────────────────────────────────────────────────┐
│ Browser (Next.js App Router + TypeScript)                               │
│ - Holds selected File + URL.createObjectURL(file) in component state    │
│ - Displays external LLM privacy notice + hosted-reset notice            │
│ - Polls GET /health on load ("Waking the server...")                    │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │
   1. POST /api/invoices/process (multipart/form-data: file)
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ FastAPI Backend (Single Worker)                                         │
│                                                                         │
│  [1] File Guardrails: magic-byte type check, size limit, SHA-256 hash   │
│         │                                                               │
│  [2] Temp File Write (try ... finally: unlink)                          │
│         │                                                               │
│  [3] Text Extraction: PyMuPDF text (digital PDF)                        │
│         └─▶ if insufficient text: rasterize / load image -> Tesseract   │
│         │                                                               │
│  [4] Structured Extraction: ExtractionProvider (LLM JSON)               │
│         └─▶ on failure/rate-limit: Regex/Heuristic Fallback             │
│         │                                                               │
│  [5] Evidence & State Engine: match values to raw text -> source_text,  │
│      format checks, LLM-vs-regex cross-check -> extracted/uncertain/    │
│      missing                                                            │
│         │                                                               │
│  [6] Deterministic Financial Validator (Decimal + currency precision)   │
│         │                                                               │
│  [7] Duplicate Detector (check RegistryRepository BEFORE insert)        │
│         │                                                               │
│  [8] Insert RegistryRecord -> Return ProcessingResponse                 │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │
   2. Clerk edits fields -> POST /api/invoices/verify (JSON: id + edits)
      - Updates same RegistryRecord in place (fields -> "corrected")
      - Recomputes normalized keys, re-runs validator + duplicate check
        (self-excluded by id)
```

**Key Architectural Decisions:**

- **Separate Python Backend vs. Next.js API Routes:** Tesseract and PyMuPDF require native binaries/C extensions that do not fit comfortably in standard serverless functions. A Dockerized FastAPI service keeps OCR, `Decimal` math, and Pydantic validation clean and testable.
- **Single-Worker Hosted Process:** Hosted mode uses an in-memory `RegistryRepository`, so running a single Uvicorn worker guarantees all requests hit the same registry state.

---

## 2. Recommended Project Folder Structure

```
invoice/
├── PRD.md
├── TECHNICAL_PLAN.md
├── TASKS.md
├── README.md
├── .env.example
├── docs/
│   ├── QUESTIONS_AND_ASSUMPTIONS.md
│   └── VERIFICATION_LOG.md
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py                      # FastAPI app, CORS, lifespan, error handlers
│   ├── config.py                    # Env settings (LLM provider, max size, repo mode)
│   ├── schemas/
│   │   ├── invoice.py               # RawInvoiceExtraction, FieldValue, LineItem, InvoiceData
│   │   ├── checks.py                # FinancialCheck, DuplicateResult, Outcome
│   │   └── responses.py             # ProcessResponse, VerifyRequest, ErrorResponse
│   ├── services/
│   │   ├── file_validator.py        # Bounded read, magic bytes, size guard, SHA-256
│   │   ├── tempfiles.py             # Context-managed temp file with guaranteed cleanup
│   │   ├── text_extractor.py        # PyMuPDF text (page cap) + pixel-bounded Tesseract OCR
│   │   ├── extraction_provider.py   # ExtractionProvider ABC + GeminiExtractionProvider
│   │   ├── regex_fallback.py        # Deterministic regex/heuristic extractor
│   │   └── evidence.py              # Verifies RawInvoiceExtraction -> wrapped InvoiceData
│   ├── validators/
│   │   ├── currencies.py            # Supported ISO 4217 precision table
│   │   └── financial.py             # Decimal line/subtotal/total/date/numeric checks
│   ├── duplicate_detection/
│   │   ├── normalize.py             # Conservative & aggressive key builders
│   │   └── matcher.py               # Tiered matching (confirmed/potential/none_found)
│   ├── storage/
│   │   ├── registry_base.py         # RegistryRepository ABC + RegistryRecord
│   │   ├── registry_memory.py       # Hosted single-worker in-memory store
│   │   └── registry_sqlite.py       # Local dev/test SQLite store
│   └── tests/
│       ├── test_financial.py
│       ├── test_duplicates.py
│       ├── test_evidence.py
│       ├── test_api_lifecycle.py
│       └── fixtures/                # Synthetic test payloads/invoices only
└── frontend/
    ├── package.json
    ├── next.config.ts
    ├── components.json              # shadcn/ui configuration
    ├── src/
    │   ├── app/
    │   │   ├── layout.tsx
    │   │   └── page.tsx             # Main single-page verification workspace
    │   ├── types/
    │   │   └── invoice.ts           # TypeScript equivalents of backend schemas
    │   ├── lib/
    │   │   ├── api.ts               # Typed fetch wrapper for /health, /process, /verify
    │   │   └── utils.ts             # shadcn/ui cn() class-merging helper
    │   ├── hooks/
    │   │   └── useInvoiceProcessing.ts  # State machine: idle -> processing -> results|error
    │   └── components/
    │       ├── ui/                  # shadcn/ui primitives (button, card, badge, input, table, alert, label)
    │       ├── UploadZone.tsx
    │       ├── ProcessingStatus.tsx
    │       ├── InvoicePreview.tsx
    │       ├── ReviewBanner.tsx
    │       ├── FieldEditor.tsx
    │       ├── LineItemsTable.tsx
    │       ├── VerificationPanel.tsx
    │       ├── DuplicatePanel.tsx
    │       └── ErrorState.tsx
```

---

## 3. Frontend Component Responsibilities

No global state library (Redux/Zustand) is needed. A single custom hook (`useInvoiceProcessing`) manages the state machine: `idle | processing | results | error`, holding `file`, `objectUrl`, `result`, `edits`, and `backendReady`. Domain components compose `shadcn/ui` primitives (`Card`, `Badge`, `Button`, `Input`, `Table`, `Alert`, `Label`) in `frontend/src/components/ui/` for accessible, consistent UI with minimal custom styling.

**Simplicity-first UI approach:** Implement the core workflow directly (`page.tsx` + `useInvoiceProcessing.ts` + a minimal set of cohesive views) before splitting everything into numerous granular components.

Core UI responsibilities:
- **Upload & Status:** Drag-and-drop / file picker (PDF, PNG, JPG), external LLM privacy notice, hosted-reset notice, `"Waking the server..."` (`/health` poll), and plain-language `{ code, message }` error card.
- **Original Preview:** Renders `objectUrl` (`<img>` for PNG/JPG, `<iframe>` for PDF) and revokes `objectUrl` on reset/unmount.
- **Outcome Banner:** Displays `Checks passed` vs. `Human review required` with icon + text label and mandatory disclaimer: _"This does not approve or authorize payment. A clerk remains responsible for the final decision."_
- **Field & Line-Item Editor:** Editable header fields and line items with state badges (`extracted`, `uncertain`, `missing`, `corrected`), expandable `source_text` evidence, and Re-verify action.
- **Verification & Duplicate Panels:** Deterministic financial checks (`pass`, `warn`, `fail`, `unverifiable`) and duplicate tier (`confirmed`, `potential`, `none_found`) listing all matched records, matched fields, and normalization level.

---

## 4. Backend Module Responsibilities

- **`services/file_validator.py`:** Performs bounded streaming reads up to `MAX_UPLOAD_MB` (default `10 MB`) so oversized uploads abort early, rejects empty files, verifies magic bytes (`%PDF-`, PNG signature, JPEG SOI), and computes `file_sha256`.
- **`services/tempfiles.py`:** Writes bytes to a scoped temporary file and deletes it unconditionally in a `finally` block.
- **`services/text_extractor.py`:** Opens PDFs with PyMuPDF (`fitz`), enforcing `MAX_PDF_PAGES` (default `10`). Extracts embedded text per page; if extracted text is below a usable threshold (e.g., `< 30` non-whitespace chars), renders pages at 250 DPI and runs `pytesseract.image_to_string` under `OCR_TIMEOUT_SECONDS` (default `30s`). Images are checked against `MAX_IMAGE_PIXELS` (default `25_000_000`) before Pillow preprocessing and Tesseract OCR.
- **`services/extraction_provider.py`:** Defines `ExtractionProvider` ABC (`extract(raw_text: str) -> RawInvoiceExtraction`). Initial implementation is `GeminiExtractionProvider` using `google-genai` with structured JSON output, temperature `0`, and `LLM_TIMEOUT_SECONDS` (default `20s`). Catches timeouts/429s/invalid JSON cleanly.
- **`services/regex_fallback.py`:** Deterministic regex/heuristic extractor returning `RawInvoiceExtraction` for invoice number, dates, currency symbols/codes, subtotal, tax, and grand total. Used both as a fallback when Gemini fails **and** as a lightweight cross-check signal.
- **`services/evidence.py`:** Takes `RawInvoiceExtraction` + `raw_text`, independently locates each extracted value in `raw_text` (exact or normalized whitespace/number/date match) to verify `source_text`, validates formats, compares LLM vs. regex where available, assigns `extracted` / `uncertain` / `missing`, and constructs the final wrapped `InvoiceData`.
- **`validators/currencies.py` & `validators/financial.py`:** Currency precision lookup and `Decimal` arithmetic checks (`ROUND_HALF_UP`).
- **`duplicate_detection/normalize.py` & `matcher.py`:** Builds conservative and aggressive keys and evaluates duplicate tiers against `RegistryRepository` (excluding `current_id`).
- **`storage/`:** `RegistryRepository` interface with `InMemoryRegistryRepository` (hosted default) and `SQLiteRegistryRepository` (local dev/tests).

---

## 5. Invoice Data Schema (Pydantic & TypeScript)

Money values are represented as `Decimal` in Python and serialized as strings (`"123.45"`) in JSON/TypeScript to avoid IEEE-754 float precision loss.

### Pydantic (Backend `schemas/`)

```python
from decimal import Decimal
from enum import Enum
from typing import Generic, Optional, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T")

class FieldState(str, Enum):
    EXTRACTED = "extracted"
    UNCERTAIN = "uncertain"
    MISSING = "missing"
    CORRECTED = "corrected"

class RawLineItem(BaseModel):
    """Unverified line item returned by ExtractionProvider (LLM or regex fallback)."""
    description: Optional[str] = None
    quantity: Optional[str] = None
    unit_price: Optional[str] = None
    line_total: Optional[str] = None

class RawInvoiceExtraction(BaseModel):
    """Unverified AI/regex response schema; backend constructs InvoiceData independently."""
    vendor_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    po_number: Optional[str] = None
    currency: Optional[str] = None
    line_items: list[RawLineItem] = Field(default_factory=list)
    subtotal: Optional[str] = None
    tax_amount: Optional[str] = None
    discount: Optional[str] = None
    grand_total: Optional[str] = None

class FieldValue(BaseModel, Generic[T]):
    value: Optional[T] = None
    state: FieldState
    source_text: Optional[str] = None
    reason: Optional[str] = None

class LineItem(BaseModel):
    description: FieldValue[str]
    quantity: FieldValue[Decimal]
    unit_price: FieldValue[Decimal]
    line_total: FieldValue[Decimal]

class InvoiceData(BaseModel):
    vendor_name: FieldValue[str]
    invoice_number: FieldValue[str]
    invoice_date: FieldValue[str]       # ISO YYYY-MM-DD when valid
    due_date: FieldValue[str]
    po_number: FieldValue[str]
    currency: FieldValue[str]           # ISO 4217 code (e.g. GBP, EUR, JPY)
    line_items: list[LineItem] = Field(default_factory=list)
    subtotal: FieldValue[Decimal]
    tax_amount: FieldValue[Decimal]
    discount: FieldValue[Decimal]
    grand_total: FieldValue[Decimal]

class CheckStatus(str, Enum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    UNVERIFIABLE = "unverifiable"

class FinancialCheck(BaseModel):
    id: str
    name: str
    status: CheckStatus
    explanation: str
    related_values: dict[str, str] = Field(default_factory=dict)

class DuplicateTier(str, Enum):
    CONFIRMED = "confirmed"
    POTENTIAL = "potential"
    NONE_FOUND = "none_found"

class DuplicateMatch(BaseModel):
    matched_id: str
    matched_vendor: Optional[str] = None
    matched_invoice_number: Optional[str] = None
    matched_total: Optional[str] = None
    matched_currency: Optional[str] = None
    matched_fields: list[str]
    level: str  # "conservative" | "aggressive" | "file_hash"

class DuplicateResult(BaseModel):
    tier: DuplicateTier
    summary: str
    matches: list[DuplicateMatch] = Field(default_factory=list)

class Outcome(str, Enum):
    CHECKS_PASSED = "checks_passed"
    REVIEW_REQUIRED = "review_required"
    PROCESSING_FAILED = "processing_failed"
```

### TypeScript (`frontend/src/types/invoice.ts`)

```typescript
export type FieldState = "extracted" | "uncertain" | "missing" | "corrected";

export interface FieldValue<T> {
  value: T | null;
  state: FieldState;
  source_text: string | null;
  reason: string | null;
}

export interface LineItem {
  description: FieldValue<string>;
  quantity: FieldValue<string>;
  unit_price: FieldValue<string>;
  line_total: FieldValue<string>;
}

export interface InvoiceData {
  vendor_name: FieldValue<string>;
  invoice_number: FieldValue<string>;
  invoice_date: FieldValue<string>;
  due_date: FieldValue<string>;
  po_number: FieldValue<string>;
  currency: FieldValue<string>;
  line_items: LineItem[];
  subtotal: FieldValue<string>;
  tax_amount: FieldValue<string>;
  discount: FieldValue<string>;
  grand_total: FieldValue<string>;
}

export type CheckStatus = "pass" | "warn" | "fail" | "unverifiable";

export interface FinancialCheck {
  id: string;
  name: string;
  status: CheckStatus;
  explanation: string;
  related_values: Record<string, string>;
}

export type DuplicateTier = "confirmed" | "potential" | "none_found";

export interface DuplicateMatch {
  matched_id: string;
  matched_vendor: string | null;
  matched_invoice_number: string | null;
  matched_total: string | null;
  matched_currency: string | null;
  matched_fields: string[];
  level: "conservative" | "aggressive" | "file_hash";
}

export interface DuplicateResult {
  tier: DuplicateTier;
  summary: string;
  matches: DuplicateMatch[];
}

export type Outcome = "checks_passed" | "review_required" | "processing_failed";

export interface InvoiceProcessResponse {
  id: string;
  extraction_mode: "llm" | "regex_fallback";
  notice: string | null;
  invoice: InvoiceData;
  checks: FinancialCheck[];
  duplicate_result: DuplicateResult;
  outcome: Outcome;
}
```

---

## 6. API Endpoints, Request & Response Formats

| Method & Path                | Request                                                | Response (`200 OK`)                                         | Notes                                                                                                            |
| ---------------------------- | ------------------------------------------------------ | ----------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `GET /health`                | None                                                   | `{ "status": "ok", "registry_mode": "memory" \| "sqlite" }` | Used by frontend on load to wake sleeping free-tier host.                                                        |
| `POST /api/invoices/process` | `multipart/form-data` (`file`)                         | `InvoiceProcessResponse`                                    | Validates file, extracts, checks financials & duplicates, inserts record.                                        |
| `POST /api/invoices/verify`  | JSON `{ "id": "<uuid>", "corrected_fields": { ... } }` | `InvoiceProcessResponse`                                    | Updates existing record, marks edited fields `corrected`, re-runs checks & duplicate detection (excluding self). |
| `DELETE /api/registry`       | None                                                   | `{ "status": "cleared" }`                                   | Guarded by `ENABLE_REGISTRY_RESET=true` env flag for testing/demo resets.                                        |

**Error Format (`400`, `413`, `415`, `422`, `500`):**

```json
{
  "code": "UNSUPPORTED_FILE_TYPE",
  "message": "Only PDF, PNG, and JPG/JPEG invoices are supported."
}
```

_Deferred (`[OPTIONAL]`):_ `POST /api/invoices/{id}/acknowledge` and `GET /api/invoices`.

---

## 7. PDF Text Extraction and Image OCR Strategy

### Library Comparison

| Option                             | Type                  | Setup / System Deps                                   | Speed & Reliability                                                                         | Cost / API Key       | Decision                                  |
| ---------------------------------- | --------------------- | ----------------------------------------------------- | ------------------------------------------------------------------------------------------- | -------------------- | ----------------------------------------- |
| **PyMuPDF (`fitz`)**               | PDF text + rasterizer | `pip install pymupdf` (self-contained wheels)         | Very fast; handles digital text + page-to-PNG rendering without external Poppler            | Free / No key        | **Selected** for PDF text & rasterization |
| `pdfplumber`                       | PDF text              | `pip install pdfplumber`                              | Good for tables, slower, still needs Poppler (`pdf2image`) for OCR rasterization            | Free / No key        | Not needed when PyMuPDF handles both      |
| **Tesseract (`pytesseract`)**      | Local OCR             | `tesseract-ocr` apt package in Docker + `pytesseract` | Reliable on clean/moderate scans; struggles on heavy skew/noise (which we flag `uncertain`) | Free / No key        | **Selected** for Core OCR                 |
| EasyOCR / PaddleOCR                | Deep-learning OCR     | PyTorch/Paddle (~1–2 GB image)                        | Better on wild fonts, but too heavy for free-tier Docker RAM/build limits                   | Free / No key        | Rejected (free-tier RAM/build risk)       |
| Cloud OCR (Textract / Document AI) | Managed OCR           | Cloud SDK + IAM                                       | High accuracy                                                                               | Paid / Billing setup | Rejected (setup & free-tier friction)     |

**Strategy:**

1. If input is PDF: open with PyMuPDF and check page count (`<= MAX_PDF_PAGES`, default `10`; reject excess pages with `422 TOO_MANY_PAGES`). Extract text per page.
2. If total non-whitespace text across pages is `< 30` characters (scanned PDF), render each page at 250 DPI (clamped to `MAX_IMAGE_PIXELS`) and run Tesseract (`pytesseract.image_to_string`) with `OCR_TIMEOUT_SECONDS` (default `30s`).
3. If input is PNG/JPG: open with Pillow, enforce `MAX_IMAGE_PIXELS` (`25_000_000`, ~`5000x5000`) to block decompression bombs, normalize orientation/color mode, and run Tesseract with `OCR_TIMEOUT_SECONDS`.
4. If resulting text is empty (`< 10` non-whitespace chars), return `422` (`EMPTY_DOCUMENT_TEXT`) and do **not** register the invoice.

---

## 8. AI-Assisted Invoice Field Extraction Strategy

### Provider Comparison

| Provider                           | Free Tier & Key                                                                                              | Setup Time                                    | Structured JSON Reliability                | Decision                               |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------ | --------------------------------------------- | ------------------------------------------ | -------------------------------------- |
| **Google Gemini (`google-genai`)** | Free tier available; API key required (server-side). _Verify current RPM/RPD limits in live Google AI docs._ | Fast (`pip install google-genai`)             | High; native `response_schema` / JSON mode | **Selected (initial AI provider)**     |
| Groq (Llama 3.x)                   | Free tier available; API key required (server-side).                                                         | Fast                                          | Good with JSON mode                        | **Not implemented** (supported via `ExtractionProvider` later if needed) |
| Local Ollama                       | No API key; local only                                                                                       | Slow on CPU; cannot run in free-tier Docker   | Varies by small model                      | Not suitable for hosted demo           |
| Regex / Heuristics only            | Free / No key                                                                                                | Fast                                          | Brittle across varied supplier layouts     | **Selected as Fallback**               |

**Strategy:**

- Keep the `ExtractionProvider` interface (`extract(raw_text: str) -> RawInvoiceExtraction`) and implement **only Gemini (`GeminiExtractionProvider`)** as the initial AI provider.
- Send **only** the extracted `raw_text` (never the file) with a strict prompt instructing Gemini to return JSON matching `RawInvoiceExtraction` (returning `null` for missing fields). The backend never trusts LLM-supplied state or confidence; `evidence.py` independently verifies `source_text` and builds `InvoiceData`.
- Enforce `LLM_TIMEOUT_SECONDS` (default `20s`) on the Gemini call.
- **Privacy:** Disclose external LLM processing in UI and `README.md`; keep API keys in backend env vars only; never log `raw_text` or extracted PII.
- **Fallback:** If the LLM key is missing, rate-limited, or errors, automatically run `regex_fallback.py`, set `extraction_mode = "regex_fallback"`, add a user notice, and mark fallback-extracted fields `uncertain`.

---

## 9. Extraction Confidence and Missing-Field Handling

We **never** trust LLM-reported confidence scores. Certainty is determined deterministically in `services/evidence.py`:

1. **`missing`:** Value is `null` or empty.
2. **`uncertain`:** Value is present, but any of the following holds:
   - Extracted via `regex_fallback`.
   - Value cannot be located in `raw_text` (neither exact substring nor normalized whitespace/number/date match), so `source_text` cannot be verified.
   - Fails format validation (e.g., unparseable date, non-numeric total, ambiguous `$` currency, or unsupported currency).
   - LLM and regex fallback both produced a value for a key field (`invoice_number`, `grand_total`, `currency`) and they disagree.
3. **`extracted`:** Value passes format checks, is located in `raw_text` with a `source_text` snippet, and has no contradiction.
4. **`corrected`:** Clerk modified the field during `POST /api/invoices/verify`.

_(Automatic Tesseract word-box confidence mapping is deferred to `[OPTIONAL]` FR-OPT-1.)_

---

## 10. Duplicate Detection Algorithm

Runs deterministically in `duplicate_detection/` against all records in `RegistryRepository` where `record.id != current_id`.

### Normalization

- **Conservative:**
  - `vendor_name` & `invoice_number`: `unicodedata.normalize("NFKC", s).strip().casefold()`, collapse internal whitespace to single space.
  - `currency`: Uppercase ISO 4217 code.
  - `grand_total`: `Decimal.quantize(currency_quantum, rounding=ROUND_HALF_UP)`.
- **Aggressive (Potential tier only):**
  - `vendor_name`: Conservative + strip punctuation + remove legal suffixes (`ltd`, `limited`, `inc`, `llc`, `plc`, `pty`, `pvt`, `gmbh`, `co`) + allow Levenshtein/SequenceMatcher ratio `>= 0.88` (for names `>= 5` chars).
  - `invoice_number`: Conservative + strip `-`, `/`, `_`, spaces + strip leading `inv`/`invoice` prefix + strip leading zeros.
  - `grand_total`: Within 1 minor unit of the currency (`±0.01` for 2-decimal currencies, `±1` for 0-decimal currencies).

### Matching Tiers & Severity Priority

**Severity Priority:** `confirmed > potential > none_found`.  
Every existing record (`record.id != current_id`) is evaluated, **all matching records are returned** in `matches` (with their matched fields and level), and `DuplicateResult.tier` is set to the highest severity found across all matches.

1. **`confirmed`:** Conservative `vendor_name` + `invoice_number` + `currency` + `grand_total` all equal an existing record. (Impossible if `invoice_number` is missing.)
2. **`potential`:** Not `confirmed` for that record, and any of:
   - **Identical `file_sha256`:** Always produces at least `potential` (`level: "file_hash"`), even when extracted values are identical or incomplete (if conservative identifiers also match, that record resolves to `confirmed`).
   - Aggressive `vendor_name` + aggressive `invoice_number` match.
   - Conservative `vendor_name` + `invoice_number` match, but `grand_total` or `currency` differs.
   - Conservative `vendor_name` + `grand_total` + `invoice_date` match when `invoice_number` is missing or differs.
3. **`none_found`:** Returned only when zero records match any rule: _"No duplicate found within the records available to this prototype."_

---

## 11. Financial Validation Rules

All checks use Python `Decimal` (`ROUND_HALF_UP`).

### Supported Currency Precision Table (`validators/currencies.py`)

- **2 decimal places (quantum `0.01`, tolerance `±0.01`):** `GBP`, `EUR`, `USD`, `CAD`, `AUD`, `NZD`, `CHF`
- **0 decimal places (quantum `1`, tolerance `±1`):** `JPY`, `KRW`
- **Missing / ambiguous / unsupported currency:** Currency check returns `warn`/`fail` and precision-dependent math checks return `unverifiable`, forcing `review_required`.

### Deterministic Checks (`validators/financial.py`)

1. **Required Fields Check:** `vendor_name`, `invoice_number`, `invoice_date`, `currency`, `grand_total` must be non-missing. Missing any → `fail`.
2. **Currency Validity Check:** Must be in the supported ISO 4217 table. Ambiguous/unsupported → `warn`/`fail`.
3. **Date Validity Check:** `invoice_date` (and `due_date` if present) must parse as valid calendar dates with plausible years (e.g. `2000–2100`); `due_date < invoice_date` → `fail`.
4. **Numeric Validity Check:** Quantities `> 0`; monetary totals non-negative (unless clearly a credit/discount; negative `grand_total` → `warn`).
5. **Line-Item Math:** For each line item with `quantity`, `unit_price`, `line_total`, and supported currency: `abs(round(qty * unit_price) - line_total) <= tolerance`. Missing components → `unverifiable`.
6. **Subtotal Check:** If `subtotal` and all `line_total`s are present (and `len(line_items) > 0`) with supported currency: `abs(sum(line_totals) - subtotal) <= tolerance`. Otherwise → `unverifiable`.
7. **Total Reconciliation:** If `subtotal` and `grand_total` are present with supported currency (treating missing `discount`/`tax_amount` as `0` only when not flagged as unmodeled): `abs((subtotal - discount + tax_amount) - grand_total) <= tolerance`. Mismatch is worded: _"Grand total does not reconcile using the captured fields."_ Missing components → `unverifiable`.

**Outcome Rule:**

- Any `fail`, `warn`, `unverifiable`, `missing` required field, `uncertain` required/monetary field, or `confirmed`/`potential` duplicate → **`review_required`**.
- Otherwise → **`checks_passed`**.

---

## 12. Error Handling and File Security

- **Bounded File Reading & Size Guard:** Stream/read upload in chunks up to `MAX_UPLOAD_MB` (default `10 MB`) + 1 byte so oversized payloads abort immediately (`413 FILE_TOO_LARGE`). Reject `0` bytes (`400 EMPTY_FILE`).
- **Magic-Byte Validation:** Inspect file header bytes (`%PDF-`, `\x89PNG`, `\xff\xd8\xff`) rather than trusting `.pdf`/`.png`/`.jpg` extensions. Reject others with `415 UNSUPPORTED_FILE_TYPE`.
- **Image Pixel & PDF Page Limits:** Enforce `MAX_IMAGE_PIXELS` (`25_000_000`) to block decompression bombs (`422 IMAGE_TOO_LARGE`) and `MAX_PDF_PAGES` (`10`) to bound rasterization/OCR cost (`422 TOO_MANY_PAGES`).
- **Processing Timeouts:** Enforce `OCR_TIMEOUT_SECONDS` (`30s`), `LLM_TIMEOUT_SECONDS` (`20s`, triggering regex fallback on timeout), and an overall request timeout (`60s` → `504 PROCESSING_TIMEOUT`).
- **Corrupt / Unreadable Files:** Catch PyMuPDF/Pillow/Tesseract exceptions and return `422 UNREADABLE_DOCUMENT` without crashing.
- **No Sensitive Logging:** Log only request ID, status code, timing, and `extraction_mode`—never log `raw_text`, vendor names, invoice numbers, or amounts.
- **CORS:** Restrict `CORSMiddleware` to configured `FRONTEND_ORIGIN` (plus `http://localhost:3000` for local dev).

---

## 13. Temporary Storage and Invoice Registry Strategy

- **Temp Files:** `tempfile.NamedTemporaryFile(delete=False)` inside `try ... finally: os.unlink(path)`. Original bytes are never persisted in the registry or database.
- **RegistryRepository Interface:**
  - `get(id) -> Optional[RegistryRecord]`
  - `list_other(exclude_id) -> list[RegistryRecord]`
  - `insert(record) -> None`
  - `update(record) -> None`
  - `clear() -> None`
- **Implementations:**
  - `InMemoryRegistryRepository`: Default when `REGISTRY_MODE=memory` (hosted demo; resets on restart/sleep).
  - `SQLiteRegistryRepository`: Used when `REGISTRY_MODE=sqlite` (local development, `pytest`, local demo).
- **Lifecycle:** `POST /process` runs duplicate detection before `insert()`; `POST /verify` calls `update()` on the same `id` and runs duplicate detection with `exclude_id=id`.

---

## 14. Testing Approach

1. **Automated Unit & Integration Tests (`pytest`, deterministic only):**
   - `test_financial.py`: Line math, subtotal, total reconciliation, `GBP` (`±0.01`) vs. `JPY` (`±1`) precision, unsupported currency → `unverifiable`, date/numeric edge cases.
   - `test_duplicates.py`: Conservative vs. aggressive normalization, `confirmed` vs. `potential` vs. `none_found`, missing invoice number behavior, SHA-256 mismatch case, self-exclusion on update.
   - `test_evidence.py`: `source_text` matching, format failure → `uncertain`, LLM-vs-regex disagreement → `uncertain`.
   - `test_api_lifecycle.py`: FastAPI `TestClient` tests for `/health`, `/process` (with mocked `ExtractionProvider`), `/verify` updating same `id`, invalid/empty file errors, and `DELETE /api/registry`.
2. **Manual Verification Log (`docs/VERIFICATION_LOG.md`):**
   - Run 5–7 **synthetic** invoices end-to-end (clean digital PDF, messy scan, missing fields, duplicate with altered formatting, arithmetic error, unsupported/corrupt file, `JPY` or unmodeled shipping fee) and record actual vs. expected results.

---

## 15. Deployment Approach

- **Frontend:** Deploy `frontend/` to **Vercel** (Next.js native, zero-config, `NEXT_PUBLIC_API_URL` env var pointing to backend).
- **Backend:** Deploy `backend/` via `Dockerfile` (`python:3.11-slim` + `tesseract-ocr` + `pip install -r requirements.txt`, single Uvicorn worker `--workers 1`) to **Render** (Free Web Service) or **Hugging Face Spaces** (Docker).
- **Fallback Ladder (if deployment spike > 45 mins):**
  1. Vercel frontend + Docker backend on Render/HF Spaces.
  2. Vercel frontend + local backend (if needed).
  3. Local frontend + local backend + 3–5 minute recorded demo video (explicitly permitted by the challenge).

---

## 16. Implementation Sequence & Feature Dependencies

Build and test everything **locally first**. Deployment is time-boxed (45-minute cap) at the end and must never block core implementation.

1. **Block 1 — Core Schemas & Extraction Pipeline (Local):** `schemas/` (`RawInvoiceExtraction` + `InvoiceData`) → `currencies.py` → `file_validator.py` (bounded read) & `tempfiles.py` → `text_extractor.py` (page/pixel/OCR timeout guards) → `extraction_provider.py` (Gemini only) + `regex_fallback.py` → `evidence.py` (independent `source_text` verification).
2. **Block 2 — Deterministic Financial Validation + Tests (Local):** `validators/financial.py` + `test_financial.py` + `test_evidence.py`.
3. **Block 3 — Registry, Duplicate Detection & API Endpoints + Tests (Local):** `storage/` → `duplicate_detection/` (`confirmed > potential > none_found`, all matches, SHA-256 always `>= potential`) → `main.py` endpoints → `test_duplicates.py` + `test_api_lifecycle.py`.
4. **Block 4 — Simple Frontend Workspace (Local):** `frontend/` Next.js + `shadcn/ui` → `types/invoice.ts` + `lib/api.ts` + `useInvoiceProcessing.ts` → core workflow UI in `page.tsx` (upload, preview, editor, verification & duplicate panels, review banner) before splitting into extra components.
5. **Block 5 — Local E2E, Synthetic Test Invoices & Verification Log:** Create 5–7 synthetic invoices, run locally end-to-end, fix bugs, write `docs/VERIFICATION_LOG.md`.
6. **Block 6 — Time-Boxed Deployment (45 min hard cap):** Dockerize `backend/` (single Uvicorn worker + Tesseract), deploy backend (Render/HF Spaces) + `frontend/` (Vercel). If >45 min, use fallback ladder (local demo + recording).
7. **Block 7 — Documentation & Demo:** Write `README.md`, `docs/QUESTIONS_AND_ASSUMPTIONS.md`, AI usage disclosure, and record 3–5 min demo.
