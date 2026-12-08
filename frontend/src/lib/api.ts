import {
  ApiErrorPayload,
  CorrectedFieldsInput,
  HealthResponse,
  InvoiceProcessResponse,
} from "../types/invoice";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") || "http://127.0.0.1:8000";

export class ApiClientError extends Error {
  code: string;
  status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.name = "ApiClientError";
    this.code = code;
    this.status = status;
  }
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (res.ok) {
    return (await res.json()) as T;
  }

  let payload: ApiErrorPayload = {
    code: "REQUEST_FAILED",
    message: `Request failed with status ${res.status}.`,
  };
  try {
    const parsed = (await res.json()) as Partial<ApiErrorPayload>;
    if (parsed && typeof parsed.code === "string" && typeof parsed.message === "string") {
      payload = { code: parsed.code, message: parsed.message };
    }
  } catch {
    // Keep default plain-language error
  }
  throw new ApiClientError(payload.code, payload.message, res.status);
}

export async function checkHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/health`, { cache: "no-store" });
  return handleResponse<HealthResponse>(res);
}

export async function processInvoiceFile(file: File): Promise<InvoiceProcessResponse> {
  const form = new FormData();
  form.append("file", file);

  const res = await fetch(`${API_BASE}/api/invoices/process`, {
    method: "POST",
    body: form,
  });
  return handleResponse<InvoiceProcessResponse>(res);
}

export async function verifyInvoiceEdits(
  id: string,
  corrected_fields: CorrectedFieldsInput
): Promise<InvoiceProcessResponse> {
  const res = await fetch(`${API_BASE}/api/invoices/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id, corrected_fields }),
  });
  return handleResponse<InvoiceProcessResponse>(res);
}

export async function clearRegistry(): Promise<{ status: string }> {
  const res = await fetch(`${API_BASE}/api/registry`, {
    method: "DELETE",
  });
  return handleResponse<{ status: string }>(res);
}
