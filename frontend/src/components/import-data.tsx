"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { AppHeader, useSignOut } from "@/components/app-header";
import { ImportHistory } from "@/components/import-history";
import { Alert } from "@/components/ui";
import { callApi, errorMessage, loadMe, SignedOutError, type Organization } from "@/lib/api";

type Template = "products" | "orders";

type Result = {
  saved: boolean;
  rows_read: number;
  rows_ready: number;
  rows_saved: number;
  rows_already_saved: number;
  error_count: number;
  errors: { row: number; column: string | null; message: string }[];
  ignored_columns: string[];
  removed_personal_columns: string[];
};

const TEMPLATES: Record<Template, { title: string; text: string; file: string }> = {
  products: {
    title: "Products",
    text: "Your styles, sizes, colours, MRP and cost. Upload these first.",
    file: "/templates/products_template.csv",
  },
  orders: {
    title: "Orders",
    text: "One row per item ordered, from any marketplace.",
    file: "/templates/orders_template.csv",
  },
};

const UPLOAD_SECONDS = 120;

export function ImportData() {
  const signOut = useSignOut();
  const [organization, setOrganization] = useState<Organization | null | undefined>(undefined);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [template, setTemplate] = useState<Template>("products");
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState<"checking" | "saving" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saves, setSaves] = useState(0);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let active = true;
    loadMe()
      .then((me) => active && setOrganization(me.organizations[0] ?? null))
      .catch((problem) => {
        if (!active) return;
        if (problem instanceof SignedOutError) void signOut();
        else setLoadError(errorMessage(problem));
      });
    return () => {
      active = false;
    };
  }, [signOut]);

  function reset(nextTemplate?: Template) {
    if (nextTemplate) setTemplate(nextTemplate);
    setFile(null);
    setResult(null);
    setError(null);
    if (fileInput.current) fileInput.current.value = "";
  }

  async function send(preview: boolean) {
    if (!file || !organization) return;
    const form = new FormData();
    form.append("organization_id", organization.id);
    form.append("template", template);
    form.append("preview", String(preview));
    form.append("file", file);
    setBusy(preview ? "checking" : "saving");
    setError(null);
    try {
      const response = await callApi("/api/v1/imports", { method: "POST", body: form }, UPLOAD_SECONDS);
      setResult(await response.json());
      if (!preview) setSaves((count) => count + 1);
    } catch (problem) {
      if (problem instanceof SignedOutError) void signOut();
      else setError(errorMessage(problem));
    } finally {
      setBusy(null);
    }
  }

  function check(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void send(true);
  }

  const canImport = organization && ["owner", "admin"].includes(organization.role);

  return (
    <>
      <AppHeader />
      <main className="mx-auto w-full max-w-5xl flex-1 space-y-8 px-6 py-12">
        <div>
          <h1 className="text-3xl font-semibold">Import data</h1>
          <p className="mt-2 text-muted">
            Upload a CSV or Excel file. We check every row and show you the result before anything is saved.
          </p>
        </div>

        {organization === undefined && !loadError && <p role="status" className="text-muted">Loading…</p>}
        {loadError && <Alert>{loadError}</Alert>}
        {organization === null && (
          <p className="text-muted">
            Set up your business first on the{" "}
            <Link href="/dashboard" className="font-medium text-navy underline">overview page</Link>.
          </p>
        )}
        {organization && !canImport && (
          <Alert>Only owners and admins of {organization.name} can import data.</Alert>
        )}

        {canImport && (
          <>
            <fieldset className="grid gap-4 sm:grid-cols-2">
              <legend className="mb-3 text-sm font-medium">1. What are you uploading?</legend>
              {(Object.keys(TEMPLATES) as Template[]).map((key) => (
                <label
                  key={key}
                  className={`flex cursor-pointer gap-3 rounded-xl border bg-white p-5 ${
                    template === key ? "border-navy ring-2 ring-accent-soft" : "border-line"
                  }`}
                >
                  <input
                    type="radio"
                    name="template"
                    value={key}
                    checked={template === key}
                    onChange={() => reset(key)}
                    className="mt-1 size-4 accent-navy"
                  />
                  <span className="space-y-1">
                    <span className="block font-semibold">{TEMPLATES[key].title}</span>
                    <span className="block text-sm text-muted">{TEMPLATES[key].text}</span>
                    <a href={TEMPLATES[key].file} download className="inline-block text-sm font-medium text-navy underline">
                      Download template
                    </a>
                  </span>
                </label>
              ))}
            </fieldset>

            <form onSubmit={check} className="space-y-4 rounded-xl border border-line bg-white p-6">
              <label className="block">
                <span className="text-sm font-medium">2. Choose a file (.csv or .xlsx, up to 5 MB)</span>
                <input
                  ref={fileInput}
                  type="file"
                  accept=".csv,.xlsx"
                  required
                  onChange={(event) => {
                    setFile(event.target.files?.[0] ?? null);
                    setResult(null);
                    setError(null);
                  }}
                  className="mt-2 block w-full text-sm file:mr-4 file:rounded-md file:border-0 file:bg-accent-soft file:px-4 file:py-2 file:font-medium file:text-navy"
                />
              </label>
              <button
                type="submit"
                disabled={!file || busy !== null}
                className="rounded-md bg-navy px-5 py-2.5 font-medium text-white disabled:opacity-60"
              >
                {busy === "checking" ? "Checking…" : "3. Check file"}
              </button>
              {error && <Alert>{error}</Alert>}
            </form>

            {result && (
              <ResultPanel
                result={result}
                template={template}
                busy={busy}
                onSave={() => void send(false)}
                onAnother={() => reset()}
              />
            )}
          </>
        )}

        {organization && <ImportHistory organizationId={organization.id} refresh={saves} />}
      </main>
    </>
  );
}

function ResultPanel({
  result,
  template,
  busy,
  onSave,
  onAnother,
}: {
  result: Result;
  template: Template;
  busy: "checking" | "saving" | null;
  onSave: () => void;
  onAnother: () => void;
}) {
  const newRows = result.saved ? result.rows_saved : result.rows_ready - result.rows_already_saved;
  const stats = [
    ["Rows in file", result.rows_read],
    [result.saved ? "Rows saved" : "Ready to save", newRows],
    ["Already saved before", result.rows_already_saved],
    ["Rows with problems", new Set(result.errors.map((e) => e.row)).size],
  ] as const;

  return (
    <section aria-live="polite" className="space-y-5 rounded-xl border border-line bg-white p-6">
      <h2 className="text-xl font-semibold">{result.saved ? "Upload saved" : "Check result"}</h2>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {stats.map(([label, value]) => (
          <div key={label} className="rounded-lg bg-canvas p-4">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="mt-1 text-2xl font-semibold">{value.toLocaleString("en-IN")}</dd>
          </div>
        ))}
      </dl>

      {result.removed_personal_columns.length > 0 && (
        <p className="rounded-md bg-accent-soft px-3 py-2 text-sm">
          These columns hold personal details, so they were removed and will not be saved:{" "}
          <strong>{result.removed_personal_columns.join(", ")}</strong>
        </p>
      )}
      {result.ignored_columns.length > 0 && (
        <p className="text-sm text-muted">Columns not used: {result.ignored_columns.join(", ")}</p>
      )}

      {result.errors.length > 0 && (
        <div className="space-y-2">
          <h3 className="font-semibold">Problems</h3>
          <div className="relative max-h-80 overflow-auto rounded-lg border border-line">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-canvas">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">Row</th>
                  <th scope="col" className="px-3 py-2 font-medium">Column</th>
                  <th scope="col" className="px-3 py-2 font-medium">Problem</th>
                </tr>
              </thead>
              <tbody>
                {result.errors.map((problem, index) => (
                  <tr key={index} className="border-t border-line">
                    <td className="px-3 py-2">{problem.row}</td>
                    <td className="px-3 py-2 font-mono text-xs">{problem.column ?? "—"}</td>
                    <td className="px-3 py-2">{problem.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {result.error_count > result.errors.length && (
            <p className="text-sm text-muted">
              Showing the first {result.errors.length} of {result.error_count} problems.
            </p>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        {!result.saved && newRows > 0 && (
          <button
            type="button"
            onClick={onSave}
            disabled={busy !== null}
            className="rounded-md bg-navy px-5 py-2.5 font-medium text-white disabled:opacity-60"
          >
            {busy === "saving" ? "Saving…" : `Save ${newRows.toLocaleString("en-IN")} ${newRows === 1 ? "row" : "rows"}`}
          </button>
        )}
        {!result.saved && newRows === 0 && (
          <p className="text-sm text-muted">Nothing new to save. Fix the problems and check the file again.</p>
        )}
        {result.saved && template === "products" && (
          <p className="text-sm text-muted">Next, upload your orders file.</p>
        )}
        <button
          type="button"
          onClick={onAnother}
          className="rounded-md border border-line px-5 py-2.5 font-medium hover:bg-accent-soft"
        >
          Upload another file
        </button>
      </div>
    </section>
  );
}
