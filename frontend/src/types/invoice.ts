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

export interface CorrectedLineItemInput {
  description: string;
  quantity: string;
  unit_price: string;
  line_total: string;
}

export interface CorrectedFieldsInput {
  vendor_name: string;
  invoice_number: string;
  invoice_date: string;
  due_date: string;
  po_number: string;
  currency: string;
  line_items: CorrectedLineItemInput[];
  subtotal: string;
  tax_amount: string;
  discount: string;
  grand_total: string;
}

export interface HealthResponse {
  status: string;
  registry_mode: "memory" | "sqlite" | string;
}

export interface ApiErrorPayload {
  code: string;
  message: string;
}
