"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiClientError,
  checkHealth,
  clearRegistry,
  processInvoiceFile,
  verifyInvoiceEdits,
} from "../lib/api";
import {
  CorrectedFieldsInput,
  CorrectedLineItemInput,
  InvoiceData,
  InvoiceProcessResponse,
} from "../types/invoice";

export type ProcessingStatus = "idle" | "processing" | "results" | "error";

export interface ErrorInfo {
  code: string;
  message: string;
}

function invoiceToEdits(inv: InvoiceData): CorrectedFieldsInput {
  return {
    vendor_name: inv.vendor_name.value ?? "",
    invoice_number: inv.invoice_number.value ?? "",
    invoice_date: inv.invoice_date.value ?? "",
    due_date: inv.due_date.value ?? "",
    po_number: inv.po_number.value ?? "",
    currency: inv.currency.value ?? "",
    subtotal: inv.subtotal.value ?? "",
    tax_amount: inv.tax_amount.value ?? "",
    discount: inv.discount.value ?? "",
    grand_total: inv.grand_total.value ?? "",
    line_items: inv.line_items.map((item) => ({
      description: item.description.value ?? "",
      quantity: item.quantity.value ?? "",
      unit_price: item.unit_price.value ?? "",
      line_total: item.line_total.value ?? "",
    })),
  };
}

export function useInvoiceProcessing() {
  const [status, setStatus] = useState<ProcessingStatus>("idle");
  const [backendReady, setBackendReady] = useState(false);
  const [registryMode, setRegistryMode] = useState<string>("memory");
  const [wakingServer, setWakingServer] = useState(true);

  const [file, setFile] = useState<File | null>(null);
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const objectUrlRef = useRef<string | null>(null);

  const [result, setResult] = useState<InvoiceProcessResponse | null>(null);
  const [edits, setEdits] = useState<CorrectedFieldsInput | null>(null);
  const [isVerifying, setIsVerifying] = useState(false);
  const [error, setError] = useState<ErrorInfo | null>(null);
  const [registryClearedNotice, setRegistryClearedNotice] = useState<string | null>(null);

  const revokeCurrentUrl = useCallback(() => {
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
    }
    setObjectUrl(null);
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function wake() {
      setWakingServer(true);
      try {
        const res = await checkHealth();
        if (!cancelled) {
          setBackendReady(true);
          setRegistryMode(res.registry_mode);
        }
      } catch {
        if (!cancelled) {
          setBackendReady(false);
        }
      } finally {
        if (!cancelled) {
          setWakingServer(false);
        }
      }
    }
    wake();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    return () => {
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
      }
    };
  }, []);

  const uploadInvoice = useCallback(
    async (selectedFile: File) => {
      revokeCurrentUrl();
      setRegistryClearedNotice(null);
      setError(null);
      setResult(null);
      setEdits(null);
      setFile(selectedFile);

      const url = URL.createObjectURL(selectedFile);
      objectUrlRef.current = url;
      setObjectUrl(url);
      setStatus("processing");

      try {
        const data = await processInvoiceFile(selectedFile);
        setResult(data);
        setEdits(invoiceToEdits(data.invoice));
        setBackendReady(true);
        setStatus("results");
      } catch (err) {
        if (err instanceof ApiClientError) {
          setError({ code: err.code, message: err.message });
        } else {
          setError({
            code: "NETWORK_ERROR",
            message:
              "Could not reach the verification backend. Please check that the server is running and try again.",
          });
        }
        setStatus("error");
      }
    },
    [revokeCurrentUrl]
  );

  const updateHeaderField = useCallback(
    (key: Exclude<keyof CorrectedFieldsInput, "line_items">, value: string) => {
      setEdits((prev) => (prev ? { ...prev, [key]: value } : prev));
    },
    []
  );

  const updateLineItem = useCallback(
    (index: number, key: keyof CorrectedLineItemInput, value: string) => {
      setEdits((prev) => {
        if (!prev) return prev;
        const nextItems = prev.line_items.map((item, idx) =>
          idx === index ? { ...item, [key]: value } : item
        );
        return { ...prev, line_items: nextItems };
      });
    },
    []
  );

  const addLineItem = useCallback(() => {
    setEdits((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        line_items: [
          ...prev.line_items,
          { description: "", quantity: "", unit_price: "", line_total: "" },
        ],
      };
    });
  }, []);

  const removeLineItem = useCallback((index: number) => {
    setEdits((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        line_items: prev.line_items.filter((_, idx) => idx !== index),
      };
    });
  }, []);

  const verifyEdits = useCallback(async () => {
    if (!result || !edits) return;
    setIsVerifying(true);
    setError(null);
    try {
      const updated = await verifyInvoiceEdits(result.id, edits);
      setResult(updated);
      setEdits(invoiceToEdits(updated.invoice));
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({
          code: "VERIFY_FAILED",
          message: "Could not re-verify the invoice edits. Please try again.",
        });
      }
    } finally {
      setIsVerifying(false);
    }
  }, [result, edits]);

  const reset = useCallback(() => {
    revokeCurrentUrl();
    setFile(null);
    setResult(null);
    setEdits(null);
    setError(null);
    setRegistryClearedNotice(null);
    setStatus("idle");
  }, [revokeCurrentUrl]);

  const resetRegistry = useCallback(async () => {
    setError(null);
    try {
      await clearRegistry();
      setRegistryClearedNotice("Test registry cleared.");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({
          code: "RESET_FAILED",
          message: "Could not clear the registry.",
        });
      }
    }
  }, []);

  return {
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
  };
}
