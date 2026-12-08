"use client";

import React, { useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  FileText,
  HelpCircle,
  Loader2,
  Plus,
  RefreshCw,
  ShieldAlert,
  Trash2,
  Upload,
} from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useInvoiceProcessing } from "@/hooks/useInvoiceProcessing";
import {
  CheckStatus,
  CorrectedFieldsInput,
  DuplicateTier,
  FieldState,
  FieldValue,
} from "@/types/invoice";

type HeaderFieldKey = Exclude<keyof CorrectedFieldsInput, "line_items">;

const HEADER_FIELDS: { key: HeaderFieldKey; label: string; placeholder?: string }[] = [
  { key: "vendor_name", label: "Vendor Name" },
  { key: "invoice_number", label: "Invoice Number" },
  { key: "invoice_date", label: "Invoice Date", placeholder: "YYYY-MM-DD" },
  { key: "due_date", label: "Due Date", placeholder: "YYYY-MM-DD" },
  { key: "po_number", label: "PO Number" },
  { key: "currency", label: "Currency (ISO)", placeholder: "GBP, EUR, USD, JPY..." },
  { key: "subtotal", label: "Subtotal" },
  { key: "tax_amount", label: "Tax / VAT" },
  { key: "discount", label: "Discount" },
  { key: "grand_total", label: "Grand Total" },
];

function FieldStateBadge({ state }: { state: FieldState }) {
  switch (state) {
    case "extracted":
      return (
        <Badge variant="secondary" className="gap-1 text-emerald-700 bg-emerald-50 border-emerald-200">
          <CheckCircle2 className="h-3 w-3" />
          Extracted
        </Badge>
      );
    case "corrected":
      return (
        <Badge variant="secondary" className="gap-1 text-blue-700 bg-blue-50 border-blue-200">
          <CheckCircle2 className="h-3 w-3" />
          Corrected
        </Badge>
      );
    case "uncertain":
      return (
        <Badge variant="secondary" className="gap-1 text-amber-800 bg-amber-50 border-amber-300">
          <AlertTriangle className="h-3 w-3" />
          Uncertain
        </Badge>
      );
    case "missing":
      return (
        <Badge variant="outline" className="gap-1 text-slate-600">
          <HelpCircle className="h-3 w-3" />
          Missing
        </Badge>
      );
  }
}

function CheckStatusBadge({ status }: { status: CheckStatus }) {
  switch (status) {
    case "pass":
      return (
        <Badge variant="secondary" className="gap-1 text-emerald-700 bg-emerald-50 border-emerald-200">
          <CheckCircle2 className="h-3 w-3" />
          Pass
        </Badge>
      );
    case "warn":
      return (
        <Badge variant="secondary" className="gap-1 text-amber-800 bg-amber-50 border-amber-300">
          <AlertTriangle className="h-3 w-3" />
          Warn
        </Badge>
      );
    case "fail":
      return (
        <Badge variant="destructive" className="gap-1">
          <AlertCircle className="h-3 w-3" />
          Fail
        </Badge>
      );
    case "unverifiable":
      return (
        <Badge variant="outline" className="gap-1 text-amber-800 border-amber-300 bg-amber-50/60">
          <HelpCircle className="h-3 w-3" />
          Cannot Verify
        </Badge>
      );
  }
}

function DuplicateTierBadge({ tier }: { tier: DuplicateTier }) {
  switch (tier) {
    case "confirmed":
      return (
        <Badge variant="destructive" className="gap-1">
          <ShieldAlert className="h-3.5 w-3.5" />
          Confirmed Duplicate
        </Badge>
      );
    case "potential":
      return (
        <Badge variant="secondary" className="gap-1 text-amber-800 bg-amber-50 border-amber-300">
          <AlertTriangle className="h-3.5 w-3.5" />
          Potential Duplicate
        </Badge>
      );
    case "none_found":
      return (
        <Badge variant="secondary" className="gap-1 text-emerald-700 bg-emerald-50 border-emerald-200">
          <CheckCircle2 className="h-3.5 w-3.5" />
          None Found
        </Badge>
      );
  }
}

export default function HomePage() {
  const {
    status,
    backendReady,
    registryMode,
    wakingServer,
    file,
    objectUrl,
    result,
    edits,
    isVerifying,
    error,
    registryClearedNotice,
    uploadInvoice,
    updateHeaderField,
    updateLineItem,
    addLineItem,
    removeLineItem,
    verifyEdits,
    reset,
    resetRegistry,
  } = useInvoiceProcessing();

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    uploadInvoice(files[0]);
  };

  const isPdf =
    file?.type === "application/pdf" || file?.name.toLowerCase().endsWith(".pdf");

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900">
      <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8 space-y-6">
        {/* Top Bar */}
        <header className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-slate-200 pb-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              SmartDocs Invoice Verification
            </h1>
            <p className="text-sm text-slate-600">
              Extract fields, run deterministic financial checks, and flag potential duplicates before payment entry.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {wakingServer ? (
              <Badge variant="outline" className="gap-1.5 text-slate-700">
                <Loader2 className="h-3 w-3 animate-spin" />
                Waking the server…
              </Badge>
            ) : backendReady ? (
              <Badge variant="secondary" className="gap-1.5 text-emerald-700 bg-emerald-50 border-emerald-200">
                <CheckCircle2 className="h-3 w-3" />
                Backend ready ({registryMode})
              </Badge>
            ) : (
              <Badge variant="destructive" className="gap-1.5">
                <AlertCircle className="h-3 w-3" />
                Backend unreachable
              </Badge>
            )}
            <Button variant="outline" size="sm" onClick={resetRegistry}>
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
              Reset Registry
            </Button>
          </div>
        </header>

        {/* Privacy & Hosted Persistence Disclosures */}
        <div className="grid gap-3 md:grid-cols-2">
          <Alert className="bg-white border-slate-200">
            <FileText className="h-4 w-4 text-slate-600" />
            <AlertTitle className="text-xs font-semibold uppercase tracking-wide text-slate-700">
              External AI & Privacy Notice
            </AlertTitle>
            <AlertDescription className="text-xs text-slate-600">
              Extracted text from uploaded invoices is sent to Google Gemini for structured field extraction. Original documents are deleted immediately after processing and are never stored.
            </AlertDescription>
          </Alert>
          <Alert className="bg-white border-slate-200">
            <AlertTriangle className="h-4 w-4 text-slate-600" />
            <AlertTitle className="text-xs font-semibold uppercase tracking-wide text-slate-700">
              Prototype Scope Notice
            </AlertTitle>
            <AlertDescription className="text-xs text-slate-600">
              {registryMode === "memory"
                ? "In hosted demo mode, the duplicate-check registry is in-memory and resets on server restart. "
                : "Local SQLite registry is active for development testing. "}
              This tool assists review only and never authorizes or initiates payment.
            </AlertDescription>
          </Alert>
        </div>

        {registryClearedNotice && (
          <Alert className="bg-emerald-50 border-emerald-200 text-emerald-900">
            <CheckCircle2 className="h-4 w-4 text-emerald-700" />
            <AlertDescription>{registryClearedNotice}</AlertDescription>
          </Alert>
        )}

        {/* IDLE: Upload Zone */}
        {status === "idle" && (
          <Card className="border-dashed border-2 border-slate-300 bg-white">
            <CardContent className="pt-8 pb-8">
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setIsDragging(false);
                  handleFiles(e.dataTransfer.files);
                }}
                className={`flex flex-col items-center justify-center rounded-lg p-8 text-center transition-colors ${
                  isDragging ? "bg-slate-100" : "bg-slate-50/60"
                }`}
              >
                <Upload className="h-10 w-10 text-slate-400 mb-3" />
                <h2 className="text-base font-medium text-slate-900">
                  Upload a supplier invoice to verify
                </h2>
                <p className="mt-1 text-sm text-slate-600">
                  Drag and drop a PDF, PNG, or JPG/JPEG file here (max 10 MB), or browse from your computer.
                </p>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                  className="hidden"
                  onChange={(e) => handleFiles(e.target.files)}
                />
                <Button
                  className="mt-4"
                  onClick={() => fileInputRef.current?.click()}
                >
                  Select Invoice File
                </Button>
              </div>
            </CardContent>
          </Card>
        )}

        {/* PROCESSING */}
        {status === "processing" && (
          <Card>
            <CardContent className="py-12 flex flex-col items-center justify-center text-center gap-3">
              <Loader2 className="h-8 w-8 animate-spin text-slate-700" />
              <div className="text-base font-medium text-slate-900">
                Processing {file?.name ?? "invoice"}…
              </div>
              <p className="text-sm text-slate-600 max-w-md">
                {wakingServer
                  ? "Waking the server and running text extraction, deterministic checks, and duplicate detection."
                  : "Extracting text, verifying source evidence, running financial checks, and checking for duplicates."}
              </p>
            </CardContent>
          </Card>
        )}

        {/* ERROR STATE */}
        {status === "error" && error && (
          <Alert variant="destructive" className="bg-red-50 border-red-200 text-red-900">
            <AlertCircle className="h-4 w-4" />
            <AlertTitle>Processing Failed ({error.code})</AlertTitle>
            <AlertDescription className="mt-2 flex flex-col gap-3">
              <span>{error.message}</span>
              <div>
                <Button variant="outline" size="sm" onClick={reset}>
                  Try Another Invoice
                </Button>
              </div>
            </AlertDescription>
          </Alert>
        )}

        {/* RESULTS VIEW */}
        {status === "results" && result && edits && (
          <div className="space-y-6">
            {/* Overall Outcome Banner */}
            {result.outcome === "checks_passed" ? (
              <Alert className="bg-emerald-50 border-emerald-300 text-emerald-950">
                <CheckCircle2 className="h-5 w-5 text-emerald-700" />
                <AlertTitle className="text-base font-semibold">
                  Checks Passed — No issues detected by implemented checks
                </AlertTitle>
                <AlertDescription className="text-sm mt-1">
                  <strong>Important:</strong> This does not approve or authorize payment. A clerk remains responsible for the final decision.
                </AlertDescription>
              </Alert>
            ) : (
              <Alert className="bg-amber-50 border-amber-300 text-amber-950">
                <AlertTriangle className="h-5 w-5 text-amber-700" />
                <AlertTitle className="text-base font-semibold">
                  Human Review Required
                </AlertTitle>
                <AlertDescription className="text-sm mt-1">
                  One or more fields, financial checks, or duplicate signals require a clerk&apos;s inspection before proceeding.
                </AlertDescription>
              </Alert>
            )}

            {result.notice && (
              <Alert className="bg-amber-50/70 border-amber-200 text-amber-900">
                <AlertTriangle className="h-4 w-4 text-amber-700" />
                <AlertTitle>Extraction Notice ({result.extraction_mode})</AlertTitle>
                <AlertDescription>{result.notice}</AlertDescription>
              </Alert>
            )}

            {error && (
              <Alert variant="destructive">
                <AlertCircle className="h-4 w-4" />
                <AlertTitle>Re-verification Error ({error.code})</AlertTitle>
                <AlertDescription>{error.message}</AlertDescription>
              </Alert>
            )}

            {/* Side-by-Side Preview & Review Panels */}
            <div className="grid gap-6 lg:grid-cols-12">
              {/* Left: Original Document Preview */}
              <Card className="lg:col-span-5 flex flex-col">
                <CardHeader className="pb-3 flex flex-row items-center justify-between space-y-0">
                  <div>
                    <CardTitle className="text-base">Original Document</CardTitle>
                    <CardDescription className="text-xs truncate max-w-[260px]">
                      {file?.name} (in-memory preview; lost on refresh)
                    </CardDescription>
                  </div>
                  <Button variant="outline" size="sm" onClick={reset}>
                    New Invoice
                  </Button>
                </CardHeader>
                <CardContent className="flex-1 min-h-[480px]">
                  {objectUrl ? (
                    isPdf ? (
                      <iframe
                        src={objectUrl}
                        title="Invoice PDF Preview"
                        className="w-full h-[640px] rounded border border-slate-200 bg-white"
                      />
                    ) : (
                      <div className="w-full max-h-[640px] overflow-auto rounded border border-slate-200 bg-white p-2 flex justify-center">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={objectUrl}
                          alt="Uploaded invoice preview"
                          className="max-w-full h-auto object-contain"
                        />
                      </div>
                    )
                  ) : (
                    <div className="text-sm text-slate-500">Preview unavailable.</div>
                  )}
                </CardContent>
              </Card>

              {/* Right: Duplicate, Financial Checks & Editable Fields */}
              <div className="lg:col-span-7 space-y-6">
                {/* Duplicate Detection Panel */}
                <Card>
                  <CardHeader className="pb-3 flex flex-row items-center justify-between space-y-0">
                    <div>
                      <CardTitle className="text-base">Duplicate Detection</CardTitle>
                      <CardDescription className="text-xs">
                        Record ID: <span className="font-mono">{result.id}</span>
                      </CardDescription>
                    </div>
                    <DuplicateTierBadge tier={result.duplicate_result.tier} />
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <p className="text-sm text-slate-700">{result.duplicate_result.summary}</p>
                    {result.duplicate_result.matches.length > 0 && (
                      <div className="space-y-2">
                        {result.duplicate_result.matches.map((m) => (
                          <div
                            key={`${m.matched_id}-${m.level}`}
                            className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs space-y-1"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-semibold text-slate-900">
                                Matched Record: <span className="font-mono">{m.matched_id}</span>
                              </span>
                              <Badge variant="outline" className="text-[11px]">
                                Level: {m.level}
                              </Badge>
                            </div>
                            <div className="text-slate-700">
                              Vendor: {m.matched_vendor ?? "—"} | Invoice #:{" "}
                              {m.matched_invoice_number ?? "—"} | Total:{" "}
                              {m.matched_currency ?? ""} {m.matched_total ?? "—"}
                            </div>
                            <div className="text-slate-600">
                              Matched fields: {m.matched_fields.join(", ")}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </CardContent>
                </Card>

                {/* Financial Validation Panel */}
                <Card>
                  <CardHeader className="pb-3">
                    <CardTitle className="text-base">Deterministic Financial Checks</CardTitle>
                    <CardDescription className="text-xs">
                      Computed with exact Decimal arithmetic (never AI).
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2">
                    {result.checks.map((chk) => (
                      <div
                        key={chk.id}
                        className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-2 rounded-md border border-slate-200 p-3"
                      >
                        <div className="space-y-0.5">
                          <div className="text-sm font-medium text-slate-900">{chk.name}</div>
                          <div className="text-xs text-slate-600">{chk.explanation}</div>
                        </div>
                        <div className="shrink-0">
                          <CheckStatusBadge status={chk.status} />
                        </div>
                      </div>
                    ))}
                  </CardContent>
                </Card>

                {/* Extracted Fields & Corrections */}
                <Card>
                  <CardHeader className="pb-3 flex flex-row items-center justify-between space-y-0">
                    <div>
                      <CardTitle className="text-base">Extracted Fields &amp; Evidence</CardTitle>
                      <CardDescription className="text-xs">
                        Edit any incorrect or missing fields and click Re-verify.
                      </CardDescription>
                    </div>
                    <Button onClick={verifyEdits} disabled={isVerifying} size="sm">
                      {isVerifying ? (
                        <>
                          <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                          Verifying…
                        </>
                      ) : (
                        "Re-verify Corrections"
                      )}
                    </Button>
                  </CardHeader>
                  <CardContent className="space-y-6">
                    <div className="grid gap-4 sm:grid-cols-2">
                      {HEADER_FIELDS.map(({ key, label, placeholder }) => {
                        const fieldMeta = result.invoice[key] as FieldValue<string>;
                        return (
                          <div key={key} className="space-y-1.5">
                            <div className="flex items-center justify-between gap-2">
                              <Label htmlFor={`field-${key}`} className="text-xs font-medium">
                                {label}
                              </Label>
                              <FieldStateBadge state={fieldMeta.state} />
                            </div>
                            <Input
                              id={`field-${key}`}
                              value={edits[key]}
                              placeholder={placeholder}
                              onChange={(e) => updateHeaderField(key, e.target.value)}
                              className="h-8 text-sm"
                            />
                            {fieldMeta.reason && (
                              <p className="text-[11px] text-amber-700">{fieldMeta.reason}</p>
                            )}
                            {fieldMeta.source_text && (
                              <p className="text-[11px] text-slate-500 truncate" title={fieldMeta.source_text}>
                                Evidence: &ldquo;{fieldMeta.source_text}&rdquo;
                              </p>
                            )}
                          </div>
                        );
                      })}
                    </div>

                    {/* Line Items Table */}
                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <Label className="text-sm font-medium">Line Items</Label>
                        <Button variant="outline" size="sm" onClick={addLineItem}>
                          <Plus className="mr-1 h-3.5 w-3.5" />
                          Add Line
                        </Button>
                      </div>
                      {edits.line_items.length === 0 ? (
                        <p className="text-xs text-slate-500 border rounded-md p-3 bg-slate-50">
                          No line items captured.
                        </p>
                      ) : (
                        <div className="rounded-md border overflow-x-auto">
                          <Table>
                            <TableHeader>
                              <TableRow>
                                <TableHead>Description</TableHead>
                                <TableHead className="w-24">Qty</TableHead>
                                <TableHead className="w-28">Unit Price</TableHead>
                                <TableHead className="w-28">Line Total</TableHead>
                                <TableHead className="w-12" />
                              </TableRow>
                            </TableHeader>
                            <TableBody>
                              {edits.line_items.map((item, idx) => (
                                <TableRow key={idx}>
                                  <TableCell>
                                    <Input
                                      value={item.description}
                                      onChange={(e) =>
                                        updateLineItem(idx, "description", e.target.value)
                                      }
                                      className="h-8 text-xs"
                                    />
                                  </TableCell>
                                  <TableCell>
                                    <Input
                                      value={item.quantity}
                                      onChange={(e) =>
                                        updateLineItem(idx, "quantity", e.target.value)
                                      }
                                      className="h-8 text-xs"
                                    />
                                  </TableCell>
                                  <TableCell>
                                    <Input
                                      value={item.unit_price}
                                      onChange={(e) =>
                                        updateLineItem(idx, "unit_price", e.target.value)
                                      }
                                      className="h-8 text-xs"
                                    />
                                  </TableCell>
                                  <TableCell>
                                    <Input
                                      value={item.line_total}
                                      onChange={(e) =>
                                        updateLineItem(idx, "line_total", e.target.value)
                                      }
                                      className="h-8 text-xs"
                                    />
                                  </TableCell>
                                  <TableCell>
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      onClick={() => removeLineItem(idx)}
                                      aria-label={`Remove line ${idx + 1}`}
                                    >
                                      <Trash2 className="h-3.5 w-3.5 text-slate-500" />
                                    </Button>
                                  </TableCell>
                                </TableRow>
                              ))}
                            </TableBody>
                          </Table>
                        </div>
                      )}
                    </div>
                  </CardContent>
                </Card>
              </div>
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
