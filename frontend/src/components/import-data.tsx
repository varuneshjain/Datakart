"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { AppHeader, useSignOut } from "@/components/app-header";
import { ImportHistory } from "@/components/import-history";
import { ImportTabs } from "@/components/marketplaces/import-tabs";
import {
  pickBusiness,
  readChosenBusiness,
  saveChosenBusiness,
} from "@/lib/business";
import { Alert } from "@/components/ui";
import {
  callApi,
  errorMessage,
  loadMe,
  SignedOutError,
  type Organization,
} from "@/lib/api";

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

/** The chosen template's tile takes a bento colour. */
const TILE_COLOURS = {
  products: "bg-teal text-white",
  orders: "bg-rust text-white",
};

const TEMPLATES: Record<
  Template,
  { title: string; text: string; file: string }
> = {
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
  const [organization, setOrganization] = useState<
    Organization | null | undefined
  >(undefined);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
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
      .then((me) => {
        if (!active) return;
        // The business chosen in the header, not simply the first one.
        setOrganizations(me.organizations);
        setOrganization(
          pickBusiness(me.organizations, readChosenBusiness()) ?? null,
        );
      })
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
      const response = await callApi(
        "/api/v1/imports",
        { method: "POST", body: form },
        UPLOAD_SECONDS,
      );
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

  const canImport =
    organization && ["owner", "admin"].includes(organization.role);

  return (
    <>
      <AppHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 space-y-8 px-4 pt-4 pb-12 sm:px-6">
        <ImportTabs />
        <div>
          <p className="text-sm font-semibold tracking-wide text-muted uppercase">
            Import data
          </p>
          <h1 className="mt-1 font-display text-3xl font-bold sm:text-4xl">
            Bring in your sales
          </h1>
          <p className="mt-2 max-w-2xl text-muted">
            Upload a CSV or Excel file. We check every row and show you the
            result before anything is saved.
          </p>
          {organization && (
            <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
              <span className="text-muted">Importing into</span>
              {organizations.length > 1 ? (
                <select
                  aria-label="Business to import into"
                  value={organization.id}
                  onChange={(event) => {
                    const next = organizations.find(
                      (o) => o.id === event.target.value,
                    );
                    if (!next) return;
                    saveChosenBusiness(next.id);
                    setOrganization(next);
                    reset();
                  }}
                  className="rounded-full border border-line bg-white px-4 py-2 font-semibold"
                >
                  {organizations.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.name}
                    </option>
                  ))}
                </select>
              ) : (
                <strong className="font-semibold">{organization.name}</strong>
              )}
            </div>
          )}
        </div>

        {organization === undefined && !loadError && (
          <p role="status" className="text-muted">
            Loading…
          </p>
        )}
        {loadError && <Alert>{loadError}</Alert>}
        {organization === null && (
          <p className="text-muted">
            Set up your business first on the{" "}
            <Link href="/dashboard" className="font-medium text-navy underline">
              overview page
            </Link>
            .
          </p>
        )}
        {organization && !canImport && (
          <Alert>
            Only owners and admins of {organization.name} can import data.
          </Alert>
        )}

        {canImport && (
          <>
            <fieldset className="grid gap-4 sm:grid-cols-2">
              <legend className="mb-3 font-display text-lg font-semibold">
                1. What are you uploading?
              </legend>
              {(Object.keys(TEMPLATES) as Template[]).map((key) => (
                <label
                  key={key}
                  className={`pop tile flex min-h-36 cursor-pointer gap-3 rounded-[28px] p-6 ${
                    template === key ? TILE_COLOURS[key] : "bg-white"
                  }`}
                >
                  <input
                    type="radio"
                    name="template"
                    value={key}
                    checked={template === key}
                    onChange={() => reset(key)}
                    className="mt-1.5 size-4 accent-navy"
                  />
                  <span className="space-y-1">
                    <span className="block font-display text-xl font-semibold">
                      {TEMPLATES[key].title}
                    </span>
                    <span
                      className={`block text-sm ${template === key ? "opacity-90" : "text-muted"}`}
                    >
                      {TEMPLATES[key].text}
                    </span>
                    <a
                      href={TEMPLATES[key].file}
                      download
                      className="inline-block pt-1 text-sm font-semibold underline"
                    >
                      Download template
                    </a>
                  </span>
                </label>
              ))}
            </fieldset>

            <form
              onSubmit={check}
              className="pop space-y-5 rounded-[28px] bg-white p-6"
            >
              <label className="block">
                <span className="font-display text-lg font-semibold">
                  2. Choose a file
                </span>
                <span className="block text-sm text-muted">
                  .csv or .xlsx, up to 5 MB
                </span>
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
                  className="mt-3 block w-full text-sm file:mr-4 file:rounded-full file:border-0 file:bg-accent-soft file:px-5 file:py-2.5 file:font-semibold file:text-navy"
                />
              </label>
              <button
                type="submit"
                disabled={!file || busy !== null}
                className="rounded-full bg-navy px-6 py-3 font-semibold text-white hover:bg-navy/90 disabled:opacity-60"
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

        {organization && (
          <ImportHistory organizationId={organization.id} refresh={saves} />
        )}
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
  const newRows = result.saved
    ? result.rows_saved
    : result.rows_ready - result.rows_already_saved;
  const problemRows = new Set(result.errors.map((e) => e.row)).size;
  const stats = [
    ["Rows in file", result.rows_read, "bg-indigo text-white"],
    [
      result.saved ? "Rows saved" : "Ready to save",
      newRows,
      "bg-teal text-white",
    ],
    [
      "Already saved before",
      result.rows_already_saved,
      "bg-amber text-amber-ink",
    ],
    [
      "Rows with problems",
      problemRows,
      problemRows > 0 ? "bg-rust text-white" : "bg-canvas",
    ],
  ] as const;

  return (
    <section
      aria-live="polite"
      className="pop space-y-5 rounded-[28px] bg-white p-6"
    >
      <h2 className="font-display text-xl font-semibold">
        {result.saved ? "Upload saved" : "Check result"}
      </h2>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {stats.map(([label, value, colours]) => (
          <div key={label} className={`rounded-2xl p-4 ${colours}`}>
            <dt className="text-sm opacity-90">{label}</dt>
            <dd className="mt-1 font-display text-3xl font-bold tabular-nums">
              {value.toLocaleString("en-IN")}
            </dd>
          </div>
        ))}
      </dl>

      {result.removed_personal_columns.length > 0 && (
        <p className="rounded-2xl bg-accent-soft px-4 py-3 text-sm">
          These columns hold personal details, so they were removed and will not
          be saved:{" "}
          <strong>{result.removed_personal_columns.join(", ")}</strong>
        </p>
      )}
      {result.ignored_columns.length > 0 && (
        <p className="text-sm text-muted">
          Columns not used: {result.ignored_columns.join(", ")}
        </p>
      )}

      {result.errors.length > 0 && (
        <div className="space-y-2">
          <h3 className="font-semibold">Problems</h3>
          <div className="relative max-h-80 overflow-auto rounded-2xl border border-line">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-canvas">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Row
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Column
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Problem
                  </th>
                </tr>
              </thead>
              <tbody>
                {result.errors.map((problem, index) => (
                  <tr key={index} className="border-t border-line">
                    <td className="px-3 py-2">{problem.row}</td>
                    <td className="px-3 py-2 font-mono text-xs">
                      {problem.column ?? "—"}
                    </td>
                    <td className="px-3 py-2">{problem.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {result.error_count > result.errors.length && (
            <p className="text-sm text-muted">
              Showing the first {result.errors.length} of {result.error_count}{" "}
              problems.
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
            className="rounded-full bg-navy px-6 py-3 font-semibold text-white hover:bg-navy/90 disabled:opacity-60"
          >
            {busy === "saving"
              ? "Saving…"
              : `Save ${newRows.toLocaleString("en-IN")} ${newRows === 1 ? "row" : "rows"}`}
          </button>
        )}
        {!result.saved && newRows === 0 && (
          <p className="text-sm text-muted">
            Nothing new to save. Fix the problems and check the file again.
          </p>
        )}
        {result.saved && template === "products" && (
          <p className="text-sm text-muted">Next, upload your orders file.</p>
        )}
        <button
          type="button"
          onClick={onAnother}
          className="rounded-full border border-line bg-white px-6 py-3 font-semibold hover:bg-accent-soft"
        >
          Upload another file
        </button>
      </div>
    </section>
  );
}
