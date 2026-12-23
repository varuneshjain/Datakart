"use client";

import { useEffect, useState } from "react";

import { useSignOut } from "@/components/app-header";
import { Alert } from "@/components/ui";
import { callApi, errorMessage, SignedOutError } from "@/lib/api";
import { downloadCsv } from "@/lib/csv";

type Upload = {
  id: string;
  file_name: string | null;
  status: "processing" | "completed" | "failed";
  rows_read: number;
  rows_saved: number;
  error_count: number;
  created_at: string;
};

const when = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

const STATUS_STYLE: Record<Upload["status"], string> = {
  completed: "bg-[#DDF3F1] text-[#0B5555]",
  failed: "bg-[#FDE7D8] text-[#8A3415]",
  processing: "bg-accent-soft text-navy",
};

/** The organization's past uploads. `refresh` changes after each save. */
export function ImportHistory({ organizationId, refresh }: { organizationId: string; refresh: number }) {
  const signOut = useSignOut();
  const [uploads, setUploads] = useState<Upload[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    callApi(`/api/v1/imports?organization_id=${encodeURIComponent(organizationId)}`)
      .then((response) => response.json())
      .then((rows: Upload[]) => {
        if (!active) return;
        setUploads(rows);
        setError(null);
      })
      .catch((problem) => {
        if (!active) return;
        if (problem instanceof SignedOutError) void signOut();
        else setError(errorMessage(problem));
      });
    return () => {
      active = false;
    };
  }, [organizationId, refresh, signOut]);

  async function download(upload: Upload) {
    setDownloading(upload.id);
    try {
      const response = await callApi(`/api/v1/imports/${upload.id}/errors`);
      const problems: { row: number; column: string | null; message: string }[] = await response.json();
      const base = (upload.file_name ?? "upload").replace(/\.[^.]+$/, "");
      downloadCsv(`${base} problems.csv`, [
        ["row", "column", "problem"],
        ...problems.map((p) => [p.row, p.column, p.message]),
      ]);
    } catch (problem) {
      if (problem instanceof SignedOutError) void signOut();
      else setError(errorMessage(problem));
    } finally {
      setDownloading(null);
    }
  }

  return (
    <section className="pop space-y-4 rounded-[28px] bg-white p-6">
      <h2 className="font-display text-xl font-semibold">Upload history</h2>
      {error && <Alert>{error}</Alert>}
      {!uploads && !error && <p role="status" className="text-muted">Loading uploads…</p>}
      {uploads?.length === 0 && <p className="text-muted">No files uploaded yet.</p>}
      {uploads && uploads.length > 0 && (
        <div className="relative overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-muted">
              <tr>
                <th scope="col" className="px-4 py-3 font-medium">Uploaded</th>
                <th scope="col" className="px-4 py-3 font-medium">File</th>
                <th scope="col" className="px-4 py-3 font-medium">Status</th>
                <th scope="col" className="px-4 py-3 text-right font-medium">Rows</th>
                <th scope="col" className="px-4 py-3 text-right font-medium">Saved</th>
                <th scope="col" className="px-4 py-3 text-right font-medium">Problems</th>
                <th scope="col" className="px-4 py-3"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {uploads.map((upload) => (
                <tr key={upload.id} className="border-t border-line">
                  <td className="px-4 py-3 whitespace-nowrap">{when.format(new Date(upload.created_at))}</td>
                  <td className="max-w-56 truncate px-4 py-3" title={upload.file_name ?? undefined}>
                    {upload.file_name ?? "—"}
                  </td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2.5 py-1 text-xs font-semibold capitalize ${STATUS_STYLE[upload.status]}`}>
                      {upload.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">{upload.rows_read.toLocaleString("en-IN")}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{upload.rows_saved.toLocaleString("en-IN")}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{upload.error_count.toLocaleString("en-IN")}</td>
                  <td className="px-4 py-3 text-right">
                    {upload.error_count > 0 && (
                      <button
                        type="button"
                        onClick={() => void download(upload)}
                        disabled={downloading === upload.id}
                        className="rounded-full border border-line px-4 py-2 text-sm font-medium whitespace-nowrap hover:bg-accent-soft disabled:opacity-60"
                      >
                        {downloading === upload.id ? "Preparing…" : "Download problems"}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
