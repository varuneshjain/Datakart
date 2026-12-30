"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Alert } from "@/components/ui";
import {
  STOCK_FIELDS,
  stockSettingsPath,
  type StockSettings,
  type StockSettingsReport,
} from "@/lib/analytics";
import { callApi } from "@/lib/api";
import { istTime } from "@/lib/format";

const same = (a: StockSettings, b: StockSettings) =>
  STOCK_FIELDS.every((f) => a[f.key] === b[f.key]);

/** Lead time, service level and overstock limit, used by the Stock and Advice pages and exports. */
export function StockSettingsSection({
  organizationId,
  fail,
}: {
  organizationId: string;
  fail: (error: unknown) => string;
}) {
  const [report, setReport] = useState<StockSettingsReport | null>(null);
  const [draft, setDraft] = useState<StockSettings | null>(null);
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    callApi(stockSettingsPath(organizationId))
      .then((response) => response.json() as Promise<StockSettingsReport>)
      .then((data) => {
        if (!active) return;
        setReport(data);
        setDraft(data.settings);
      })
      .catch((error) => active && setProblem(fail(error)));
    return () => {
      active = false;
    };
  }, [organizationId, fail]);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!draft) return;
    setState("saving");
    setProblem(null);
    try {
      const response = await callApi(stockSettingsPath(organizationId), {
        method: "PUT",
        body: JSON.stringify(draft),
      });
      const data = (await response.json()) as StockSettingsReport;
      setReport(data);
      setDraft(data.settings);
      setState("saved");
    } catch (error) {
      setProblem(fail(error));
      setState("idle");
    }
  }

  return (
    <section className="pop space-y-4 rounded-[28px] bg-white p-6">
      <div>
        <h2 className="font-display text-xl font-semibold">Stock planning</h2>
        <p className="mt-1 text-sm text-muted">
          Your data does not say how long suppliers take, so set it here. The
          Stock and Advice pages and their exports use these values for everyone
          in this business.
        </p>
      </div>

      {!report && !problem && (
        <p role="status" className="text-sm text-muted">
          Loading…
        </p>
      )}

      {report && draft && (
        <form onSubmit={save} className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            {STOCK_FIELDS.map((f) => (
              <label key={f.key} className="text-sm">
                <span className="mb-1 block text-xs text-muted">{f.label}</span>
                <input
                  type="number"
                  required
                  min={f.min}
                  max={f.max}
                  step={f.step}
                  disabled={!report.can_edit}
                  value={draft[f.key]}
                  onChange={(event) => {
                    setDraft({ ...draft, [f.key]: Number(event.target.value) });
                    setState("idle");
                  }}
                  className="w-40 rounded-full border border-line bg-canvas px-4 py-2.5 tabular-nums outline-none focus:border-accent focus:bg-white disabled:opacity-60"
                />
              </label>
            ))}
          </div>

          <ul className="space-y-1 text-sm text-muted">
            <li>
              <span className="text-ink">Lead time:</span> days from placing an
              order with your supplier to having the stock, and how much that
              usually varies.
            </li>
            <li>
              <span className="text-ink">Service level:</span> how often you
              want to have stock when it sells. Higher means more safety stock.
            </li>
            <li>
              <span className="text-ink">Overstock after:</span> stock that
              would last longer than this many days is flagged as too much.
            </li>
          </ul>

          {report.can_edit && (
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={state === "saving" || same(draft, report.settings)}
                className="rounded-full bg-navy px-5 py-2.5 text-sm font-semibold text-white hover:bg-navy/90 disabled:opacity-50"
              >
                {state === "saving" ? "Saving…" : "Save stock settings"}
              </button>
              <button
                type="button"
                disabled={same(draft, report.defaults)}
                onClick={() => {
                  setDraft(report.defaults);
                  setState("idle");
                }}
                className="rounded-full border border-line px-4 py-2 text-sm hover:bg-accent-soft disabled:opacity-50"
              >
                Use the defaults
              </button>
              {state === "saved" && (
                <span role="status" className="text-sm text-teal">
                  Saved.
                </span>
              )}
            </div>
          )}

          <p className="text-sm text-muted">
            {report.saved
              ? `Saved by ${report.saved.updated_by} on ${istTime(report.saved.updated_at)}.`
              : `Nothing saved yet, so the defaults are used: ${report.defaults.lead_time_days} ± ${report.defaults.lead_time_sd_days} days, ${report.defaults.service_level}% service level, overstock after ${report.defaults.overstock_days} days.`}
            {!report.can_edit && " Only owners and admins can change these."}
          </p>
        </form>
      )}

      {problem && <Alert>{problem}</Alert>}
    </section>
  );
}
