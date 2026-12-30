"use client";

import { useEffect, useRef, useState } from "react";

import { REPORT_TIMEOUT_SECONDS } from "@/components/sales/use-sales-report";
import {
  callApi,
  errorMessage,
  SignedOutError,
  type Organization,
} from "@/lib/api";

export type ExportReport =
  "products" | "pricing" | "stock" | "customers" | "advice";

const FORMATS = [
  { id: "csv", label: "CSV", note: "for any spreadsheet" },
  { id: "xlsx", label: "Excel", note: ".xlsx" },
  { id: "pdf", label: "PDF", note: "to print or share" },
] as const;

/** Exports use the page's own filters: the query of the page's report URL. */
export function exportPath(
  report: ExportReport,
  pagePath: string,
  format: string,
): string {
  const params = new URLSearchParams(pagePath.split("?")[1] ?? "");
  params.delete("refresh");
  params.set("format", format);
  return `/api/v1/exports/${report}?${params}`;
}

/** Download the page's table. Shown to owners, admins and analysts; viewers cannot export. */
export function ExportMenu({
  report,
  pagePath,
  organization,
  onSignedOut,
}: {
  report: ExportReport;
  pagePath: string;
  organization: Organization;
  onSignedOut: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function close(event: MouseEvent | KeyboardEvent) {
      if (
        event instanceof KeyboardEvent
          ? event.key === "Escape"
          : !box.current?.contains(event.target as Node)
      )
        setOpen(false);
    }
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  if (!["owner", "admin", "analyst"].includes(organization.role)) return null;

  async function download(format: string) {
    setBusy(format);
    setProblem(null);
    try {
      const response = await callApi(
        exportPath(report, pagePath, format),
        {},
        REPORT_TIMEOUT_SECONDS,
      );
      const blob = await response.blob();
      const disposition = response.headers.get("Content-Disposition") ?? "";
      const name =
        /filename="([^"]+)"/.exec(disposition)?.[1] ??
        `datakart-${report}.${format}`;
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = name;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      setOpen(false);
    } catch (error) {
      if (error instanceof SignedOutError) onSignedOut();
      else setProblem(errorMessage(error));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="rounded-full border border-line bg-white px-4 py-2.5 text-sm font-semibold hover:bg-accent-soft"
      >
        Export
      </button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 z-20 mt-2 w-56 rounded-2xl border border-line bg-white p-2 shadow-lg"
        >
          {FORMATS.map((f) => (
            <button
              key={f.id}
              type="button"
              role="menuitem"
              disabled={busy !== null}
              onClick={() => download(f.id)}
              className="flex w-full items-baseline justify-between rounded-xl px-3 py-2 text-left text-sm hover:bg-accent-soft disabled:opacity-50"
            >
              <span className="font-semibold">
                {busy === f.id ? "Preparing…" : f.label}
              </span>
              <span className="text-xs text-muted">{f.note}</span>
            </button>
          ))}
          <p className="px-3 pt-1 pb-1 text-xs text-muted">
            Uses the filters on this page.
          </p>
        </div>
      )}
      {problem && (
        <p
          role="alert"
          className="absolute right-0 mt-2 w-64 rounded-xl bg-white p-3 text-sm text-rust shadow"
        >
          {problem}
        </p>
      )}
    </div>
  );
}
