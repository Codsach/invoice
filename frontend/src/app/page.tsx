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
  CardFooter,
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
  { key: "vendor_name", label: "Vendor Name", placeholder: "Supplier name" },
  { key: "invoice_number", label: "Invoice Number", placeholder: "e.g. INV-2026-001" },
  { key: "invoice_date", label: "Invoice Date", placeholder: "YYYY-MM-DD" },
  { key: "due_date", label: "Due Date", placeholder: "YYYY-MM-DD" },
  { key: "po_number", label: "PO Number", placeholder: "Optional" },
  { key: "currency", label: "Currency (ISO 4217)", placeholder: "INR, GBP, EUR, USD, JPY" },
  { key: "subtotal", label: "Subtotal", placeholder: "0.00" },
  { key: "tax_amount", label: "Tax / VAT", placeholder: "0.00" },
  { key: "discount", label: "Discount", placeholder: "0.00" },
  { key: "grand_total", label: "Grand Total", placeholder: "0.00" },
];

function FieldStateBadge({ state }: { state: FieldState }) {
  switch (state) {
    case "extracted":
      return (
        <Badge
          variant="secondary"
          className="gap-1 border-emerald-200 bg-emerald-50 text-emerald-700"
        >
          <CheckCircle2 className="h-3 w-3" />
          Extracted
        </Badge>
      );
    case "corrected":
      return (
        <Badge
          variant="secondary"
          className="gap-1 border-blue-200 bg-blue-50 text-blue-700"
        >
          <CheckCircle2 className="h-3 w-3" />
          Corrected
        </Badge>
      );
    case "uncertain":
      return (
        <Badge
          variant="secondary"
          className="gap-1 border-amber-300 bg-amber-50 text-amber-800"
        >
          <AlertTriangle className="h-3 w-3" />
          Uncertain
        </Badge>
      );
    case "missing":
      return (
        <Badge variant="outline" className="gap-1 text-muted-foreground">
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
        <Badge
          variant="secondary"
          className="gap-1 border-emerald-200 bg-emerald-50 text-emerald-700"
        >
          <CheckCircle2 className="h-3 w-3" />
          Pass
        </Badge>
      );
    case "warn":
      return (
        <Badge
          variant="secondary"
          className="gap-1 border-amber-300 bg-amber-50 text-amber-800"
        >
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
        <Badge
          variant="outline"
          className="gap-1 border-amber-300 bg-amber-50/70 text-amber-800"
        >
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
        <Badge
          variant="secondary"
          className="gap-1 border-amber-300 bg-amber-50 text-amber-800"
        >
          <AlertTriangle className="h-3.5 w-3.5" />
          Potential Duplicate
        </Badge>
      );
    case "none_found":
      return (
        <Badge
          variant="secondary"
          className="gap-1 border-emerald-200 bg-emerald-50 text-emerald-700"
        >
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
    <div className="min-h-screen bg-muted/30 text-foreground">
      {/* Sticky Top Navbar */}
      <header className="sticky top-0 z-10 border-b bg-background/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <FileText className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-semibold leading-tight tracking-tight">
                SmartDocs Invoice Verification
              </h1>
              <p className="text-xs text-muted-foreground">
                Extract structured fields, verify arithmetic, and flag duplicates before payment entry.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {wakingServer ? (
              <Badge variant="outline" className="h-7 gap-1.5 px-2.5 text-xs">
                <Loader2 className="h-3 w-3 animate-spin" />
                Waking the server…
              </Badge>
            ) : backendReady ? (
              <Badge
                variant="secondary"
                className="h-7 gap-1.5 border-emerald-200 bg-emerald-50 px-2.5 text-xs text-emerald-700"
              >
                <CheckCircle2 className="h-3 w-3" />
                Backend ready ({registryMode})
              </Badge>
            ) : (
              <Badge variant="destructive" className="h-7 gap-1.5 px-2.5 text-xs">
                <AlertCircle className="h-3 w-3" />
                Backend unreachable
              </Badge>
            )}

            <Button variant="outline" size="sm" onClick={resetRegistry}>
              <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
              Reset Registry
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        {/* Privacy & Scope Disclosures */}
        <section className="grid gap-4 md:grid-cols-2">
          <Alert className="bg-card shadow-xs">
            <FileText className="h-4 w-4 text-muted-foreground" />
            <AlertTitle className="text-xs font-semibold uppercase tracking-wide">
              External AI &amp; Privacy Notice
            </AlertTitle>
            <AlertDescription className="text-xs leading-relaxed">
              Extracted invoice text is sent to Google Gemini for structured field extraction.
              Uploaded files are deleted immediately after processing and are never stored.
            </AlertDescription>
          </Alert>

          <Alert className="bg-card shadow-xs">
            <AlertTriangle className="h-4 w-4 text-muted-foreground" />
            <AlertTitle className="text-xs font-semibold uppercase tracking-wide">
              Prototype Scope Notice
            </AlertTitle>
            <AlertDescription className="text-xs leading-relaxed">
              {registryMode === "memory"
                ? "Hosted demo mode stores duplicate history in memory and resets on server restart. "
                : "Local SQLite registry is active for development testing. "}
              This tool assists human review only and never authorizes payment.
            </AlertDescription>
          </Alert>
        </section>

        {registryClearedNotice && (
          <Alert className="border-emerald-200 bg-emerald-50 text-emerald-900">
            <CheckCircle2 className="h-4 w-4 text-emerald-700" />
            <AlertTitle className="text-sm font-medium">Registry Cleared</AlertTitle>
            <AlertDescription className="text-emerald-800">
              {registryClearedNotice}
            </AlertDescription>
          </Alert>
        )}

        {/* IDLE: Upload Zone */}
        {status === "idle" && (
          <Card className="shadow-xs">
            <CardHeader>
              <CardTitle className="text-base">Upload Supplier Invoice</CardTitle>
              <CardDescription>
                Upload a digital PDF, scanned PDF, or image to extract fields and run verification checks.
              </CardDescription>
            </CardHeader>
            <CardContent>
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
                className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-12 text-center transition-colors ${
                  isDragging
                    ? "border-primary bg-primary/5"
                    : "border-border bg-muted/30 hover:bg-muted/50"
                }`}
              >
                <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-background shadow-xs border">
                  <Upload className="h-5 w-5 text-muted-foreground" />
                </div>
                <h2 className="text-base font-medium">
                  Drag and drop your invoice here
                </h2>
                <p className="mt-1 max-w-md text-sm text-muted-foreground">
                  Supports PDF, PNG, and JPG/JPEG up to 10 MB (max 10 pages for PDFs).
                </p>

                <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
                  <Badge variant="outline">PDF</Badge>
                  <Badge variant="outline">PNG</Badge>
                  <Badge variant="outline">JPG / JPEG</Badge>
                  <Badge variant="outline">Max 10 MB</Badge>
                </div>

                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                  className="hidden"
                  onChange={(e) => handleFiles(e.target.files)}
                />
                <Button
                  className="mt-6"
                  onClick={() => fileInputRef.current?.click()}
                >
                  <Upload className="mr-2 h-4 w-4" />
                  Select Invoice File
                </Button>
              </div>
            </CardContent>
          </Card>
        )}

        {/* PROCESSING */}
        {status === "processing" && (
          <Card className="shadow-xs">
            <CardContent className="flex flex-col items-center justify-center gap-3 py-16 text-center">
              <Loader2 className="h-9 w-9 animate-spin text-primary" />
              <div className="text-base font-medium">
                Processing <span className="font-mono text-sm">{file?.name ?? "invoice"}</span>…
              </div>
              <p className="max-w-md text-sm text-muted-foreground">
                {wakingServer
                  ? "Waking the server and running text extraction, deterministic checks, and duplicate detection."
                  : "Extracting text, verifying source evidence, running financial checks, and checking for duplicates."}
              </p>
            </CardContent>
          </Card>
        )}

        {/* ERROR STATE */}
        {status === "error" && error && (
          <Alert variant="destructive" className="border-destructive/30 bg-destructive/5">
            <AlertCircle className="h-4 w-4" />
            <AlertTitle className="font-semibold">
              Processing Failed ({error.code})
            </AlertTitle>
            <AlertDescription className="mt-2 flex flex-col gap-4">
              <span>{error.message}</span>
              <div>
                <Button variant="outline" size="sm" onClick={reset}>
                  Upload Another Invoice
                </Button>
              </div>
            </AlertDescription>
          </Alert>
        )}

        {/* RESULTS VIEW */}
        {status === "results" && result && edits && (
          <div className="space-y-6">
            {/* Overall Outcome Banner */}
            <div className="flex flex-col gap-3 sm:flex-row sm:items-stretch">
              {result.outcome === "checks_passed" ? (
                <Alert className="flex-1 border-emerald-300 bg-emerald-50 text-emerald-950">
                  <CheckCircle2 className="h-5 w-5 text-emerald-700" />
                  <AlertTitle className="text-base font-semibold">
                    Checks Passed — No issues detected by implemented checks
                  </AlertTitle>
                  <AlertDescription className="mt-1 text-sm text-emerald-900">
                    <strong>Important:</strong> This does not approve or authorize payment. A clerk
                    remains responsible for the final decision.
                  </AlertDescription>
                </Alert>
              ) : (
                <Alert className="flex-1 border-amber-300 bg-amber-50 text-amber-950">
                  <AlertTriangle className="h-5 w-5 text-amber-700" />
                  <AlertTitle className="text-base font-semibold">
                    Human Review Required
                  </AlertTitle>
                  <AlertDescription className="mt-1 text-sm text-amber-900">
                    One or more fields, financial checks, or duplicate signals require a clerk&apos;s
                    inspection before proceeding.
                  </AlertDescription>
                </Alert>
              )}

              <div className="flex items-center sm:justify-end">
                <Button variant="outline" onClick={reset} className="w-full sm:w-auto">
                  <Upload className="mr-2 h-4 w-4" />
                  New Invoice
                </Button>
              </div>
            </div>

            {result.notice && (
              <Alert className="border-amber-200 bg-amber-50/70 text-amber-950">
                <AlertTriangle className="h-4 w-4 text-amber-700" />
                <AlertTitle>Extraction Notice ({result.extraction_mode})</AlertTitle>
                <AlertDescription className="text-amber-900">{result.notice}</AlertDescription>
              </Alert>
            )}

            {error && (
              <Alert variant="destructive">
                <AlertCircle className="h-4 w-4" />
                <AlertTitle>Re-verification Error ({error.code})</AlertTitle>
                <AlertDescription>{error.message}</AlertDescription>
              </Alert>
            )}

            {/* Side-by-Side Workspace */}
            <div className="grid items-start gap-6 lg:grid-cols-12">
              {/* Left: Sticky Original Document Preview */}
              <Card className="shadow-xs lg:sticky lg:top-20 lg:col-span-5">
                <CardHeader className="border-b pb-4">
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle className="text-base">Original Document</CardTitle>
                    <Badge variant="outline" className="font-mono text-[11px]">
                      {isPdf ? "PDF" : "IMAGE"}
                    </Badge>
                  </div>
                  <CardDescription className="truncate text-xs">
                    {file?.name} · In-memory preview (cleared on refresh)
                  </CardDescription>
                </CardHeader>
                <CardContent className="pt-4">
                  {objectUrl ? (
                    isPdf ? (
                      <iframe
                        src={objectUrl}
                        title="Invoice PDF Preview"
                        className="h-[680px] w-full rounded-md border bg-white"
                      />
                    ) : (
                      <div className="flex max-h-[680px] w-full justify-center overflow-auto rounded-md border bg-white p-2">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={objectUrl}
                          alt="Uploaded invoice preview"
                          className="h-auto max-w-full object-contain"
                        />
                      </div>
                    )
                  ) : (
                    <div className="py-12 text-center text-sm text-muted-foreground">
                      Preview unavailable.
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Right: Duplicate, Financial Checks & Editable Fields */}
              <div className="space-y-6 lg:col-span-7">
                {/* Duplicate Detection Card */}
                <Card className="shadow-xs">
                  <CardHeader className="border-b pb-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <CardTitle className="text-base">Duplicate Detection</CardTitle>
                        <CardDescription className="mt-0.5 text-xs">
                          Record ID: <span className="font-mono">{result.id}</span>
                        </CardDescription>
                      </div>
                      <DuplicateTierBadge tier={result.duplicate_result.tier} />
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3 pt-4">
                    <p className="text-sm text-muted-foreground">
                      {result.duplicate_result.summary}
                    </p>
                    {result.duplicate_result.matches.length > 0 && (
                      <div className="space-y-2.5">
                        {result.duplicate_result.matches.map((m, index) => (
                          <div
                            key={`${m.matched_id}-${m.level}`}
                            className="space-y-1.5 rounded-lg border bg-muted/40 p-3 text-xs"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-medium">
                                Matching Record {index + 1}
                              </span>
                              <Badge variant="outline" className="text-[11px]">
                                Level: {m.level}
                              </Badge>
                            </div>
                            <div className="grid gap-1 text-muted-foreground sm:grid-cols-3">
                              <div>
                                <span className="font-medium text-foreground">Vendor:</span>{" "}
                                {m.matched_vendor ?? "—"}
                              </div>
                              <div>
                                <span className="font-medium text-foreground">Invoice #:</span>{" "}
                                {m.matched_invoice_number ?? "—"}
                              </div>
                              <div>
                                <span className="font-medium text-foreground">Total:</span>{" "}
                                {m.matched_currency ?? ""} {m.matched_total ?? "—"}
                              </div>
                            </div>
                            <div className="text-muted-foreground">
                              <span className="font-medium text-foreground">Matched fields:</span>{" "}
                              {m.matched_fields.join(", ")}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </CardContent>
                </Card>

                {/* Financial Validation Card */}
                <Card className="shadow-xs">
                  <CardHeader className="border-b pb-4">
                    <CardTitle className="text-base">Deterministic Financial Checks</CardTitle>
                    <CardDescription className="text-xs">
                      Computed with exact Python Decimal arithmetic (never delegated to AI).
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="divide-y pt-2">
                    {result.checks.map((chk) => (
                      <div
                        key={chk.id}
                        className="flex flex-col gap-2 py-3 first:pt-2 last:pb-1 sm:flex-row sm:items-center sm:justify-between"
                      >
                        <div className="space-y-0.5 pr-4">
                          <div className="text-sm font-medium">{chk.name}</div>
                          <div className="text-xs text-muted-foreground">{chk.explanation}</div>
                          {chk.related_values?.root_cause && (
                            <div className="text-[11px] font-medium text-amber-700">
                              Root cause: fix {chk.related_values.root_cause.replace(/_/g, " ")} first
                            </div>
                          )}
                        </div>
                        <div className="shrink-0">
                          <CheckStatusBadge status={chk.status} />
                        </div>
                      </div>
                    ))}
                  </CardContent>
                </Card>

                {/* Extracted Fields & Corrections Card */}
                <Card className="shadow-xs">
                  <CardHeader className="border-b pb-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <CardTitle className="text-base">Extracted Fields &amp; Evidence</CardTitle>
                        <CardDescription className="mt-0.5 text-xs">
                          Review source evidence, correct any misread values, and re-verify.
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
                    </div>
                  </CardHeader>

                  <CardContent className="space-y-6 pt-5">
                    <div className="grid grid-cols-1 gap-x-5 gap-y-4 sm:grid-cols-2">
                      {HEADER_FIELDS.map(({ key, label, placeholder }) => {
                        const fieldMeta = result.invoice[key] as FieldValue<string>;
                        return (
                          <div key={key} className="space-y-1.5">
                            <div className="flex min-h-6 items-center justify-between gap-2">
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
                              className="h-9 text-sm"
                            />
                            {fieldMeta.reason && (
                              <p className="text-[11px] leading-snug text-amber-700">
                                {fieldMeta.reason}
                              </p>
                            )}
                            {fieldMeta.source_text && (
                              <p
                                className="truncate text-[11px] text-muted-foreground"
                                title={fieldMeta.source_text}
                              >
                                {fieldMeta.value &&
                                fieldMeta.source_text.toLowerCase() !==
                                  String(fieldMeta.value).toLowerCase()
                                  ? `Normalized: ${fieldMeta.value} · Original: "${fieldMeta.source_text}"`
                                  : `Evidence: "${fieldMeta.source_text}"`}
                              </p>
                            )}
                          </div>
                        );
                      })}
                    </div>

                    {/* Line Items Table */}
                    <div className="space-y-3 border-t pt-5">
                      <div className="flex items-center justify-between">
                        <div>
                          <Label className="text-sm font-medium">Line Items</Label>
                          <p className="text-xs text-muted-foreground">
                            Edit, add, or remove line items to verify subtotal arithmetic.
                          </p>
                        </div>
                        <Button variant="outline" size="sm" onClick={addLineItem}>
                          <Plus className="mr-1 h-3.5 w-3.5" />
                          Add Line
                        </Button>
                      </div>

                      {edits.line_items.length === 0 ? (
                        <div className="rounded-lg border bg-muted/30 p-4 text-center text-xs text-muted-foreground">
                          No line items captured. Click &ldquo;Add Line&rdquo; to enter line items manually.
                        </div>
                      ) : (
                        <div className="overflow-x-auto rounded-lg border">
                          <Table>
                            <TableHeader>
                              <TableRow>
                                <TableHead className="min-w-[180px]">Description</TableHead>
                                <TableHead className="w-24">Qty</TableHead>
                                <TableHead className="w-28">Unit Price</TableHead>
                                <TableHead className="w-28">Line Total</TableHead>
                                <TableHead className="w-12 text-right" />
                              </TableRow>
                            </TableHeader>
                            <TableBody>
                              {edits.line_items.map((item, idx) => (
                                <TableRow key={idx}>
                                  <TableCell>
                                    <Input
                                      value={item.description}
                                      placeholder="Item description"
                                      onChange={(e) =>
                                        updateLineItem(idx, "description", e.target.value)
                                      }
                                      className="h-8 text-xs"
                                    />
                                  </TableCell>
                                  <TableCell>
                                    <Input
                                      value={item.quantity}
                                      placeholder="1"
                                      onChange={(e) =>
                                        updateLineItem(idx, "quantity", e.target.value)
                                      }
                                      className="h-8 text-xs"
                                    />
                                  </TableCell>
                                  <TableCell>
                                    <Input
                                      value={item.unit_price}
                                      placeholder="0.00"
                                      onChange={(e) =>
                                        updateLineItem(idx, "unit_price", e.target.value)
                                      }
                                      className="h-8 text-xs"
                                    />
                                  </TableCell>
                                  <TableCell>
                                    <Input
                                      value={item.line_total}
                                      placeholder="0.00"
                                      onChange={(e) =>
                                        updateLineItem(idx, "line_total", e.target.value)
                                      }
                                      className="h-8 text-xs"
                                    />
                                  </TableCell>
                                  <TableCell className="text-right">
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      onClick={() => removeLineItem(idx)}
                                      aria-label={`Remove line ${idx + 1}`}
                                    >
                                      <Trash2 className="h-3.5 w-3.5 text-muted-foreground" />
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

                  <CardFooter className="flex justify-end border-t bg-muted/20 py-3">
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
                  </CardFooter>
                </Card>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
