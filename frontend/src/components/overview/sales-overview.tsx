"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { CategoryTable, MarketplaceTable, MonthlyChart, TopProducts } from "@/components/overview/charts";
import { Kpis } from "@/components/overview/kpis";
import { Alert } from "@/components/ui";
import { MARKETPLACES, loadSales, type QuickPeriod, type SalesReport } from "@/lib/analytics";
import { errorMessage, SignedOutError, type Organization } from "@/lib/api";
import { dayLabel, monthLabel } from "@/lib/format";

const PERIODS: { id: QuickPeriod; label: string }[] = [
  { id: "30d", label: "30 days" },
  { id: "90d", label: "90 days" },
  { id: "12m", label: "12 months" },
  { id: "all", label: "All data" },
];

/** Says when the first or last month is only partly inside the period. */
function monthNote(report: SalesReport): string {
  const { start, end } = report.period;
  const lastDay = new Date(Date.UTC(Number(end.slice(0, 4)), Number(end.slice(5, 7)), 0)).getUTCDate();
  const parts = [];
  if (!start.endsWith("-01")) parts.push(`${monthLabel(start.slice(0, 7))} counts from ${dayLabel(start)}`);
  if (Number(end.slice(8)) !== lastDay) parts.push(`${monthLabel(end.slice(0, 7))} counts up to ${dayLabel(end)}`);
  return [...parts, "Hover a bar to see orders and units."].join(". ").replace(".. ", ". ");
}

type Result = { key: string } & ({ report: SalesReport } | { error: string });

export function SalesOverview({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  const [period, setPeriod] = useState<QuickPeriod>("90d");
  const [marketplace, setMarketplace] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [shown, setShown] = useState<SalesReport | null>(null);
  const key = `${organization.id}|${period}|${marketplace}|${attempt}`;

  useEffect(() => {
    let active = true;
    loadSales(organization.id, period, marketplace)
      .then((report) => {
        if (!active) return;
        setResult({ key, report });
        setShown(report);
      })
      .catch((error) => {
        if (!active) return;
        if (error instanceof SignedOutError) onSignedOut();
        else setResult({ key, error: errorMessage(error) });
      });
    return () => {
      active = false;
    };
  }, [organization.id, period, marketplace, key, onSignedOut]);

  const loading = result?.key !== key;
  const canImport = organization.role === "owner" || organization.role === "admin";

  if (!result) {
    return (
      <p role="status" className="text-muted">
        Loading sales…
      </p>
    );
  }
  if ("error" in result && !loading) {
    return (
      <div className="max-w-md space-y-4">
        <Alert>{result.error}</Alert>
        <button
          type="button"
          onClick={() => setAttempt((n) => n + 1)}
          className="rounded-md border border-line bg-white px-4 py-2 text-sm font-medium hover:bg-accent-soft"
        >
          Try again
        </button>
      </div>
    );
  }
  if (shown && !shown.data_range) {
    return (
      <section className="rounded-xl border border-line bg-white p-6">
        <h2 className="text-lg font-semibold">No sales yet</h2>
        <p className="mt-1 text-muted">
          This dashboard fills in from your orders. Upload your products first, then your orders.
        </p>
        {canImport ? (
          <Link
            href="/dashboard/import"
            className="mt-4 inline-block rounded-md bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy/90"
          >
            Import your data
          </Link>
        ) : (
          <p className="mt-3 text-sm text-muted">Ask an owner or admin of this business to import orders.</p>
        )}
      </section>
    );
  }

  return (
    <div className="space-y-6">
      {shown?.is_demo && (
        <p className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <strong className="font-semibold tracking-wide">SYNTHETIC DEMO DATA</strong> · These numbers are made
          up for practice. They do not come from a real marketplace.
        </p>
      )}

      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold">Sales overview</h2>
          {shown && (
            <p className="mt-1 text-sm text-muted">
              {dayLabel(shown.period.start)} – {dayLabel(shown.period.end)} · data up to{" "}
              {dayLabel(shown.data_range!.last_day)}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <div role="group" aria-label="Period" className="flex rounded-lg border border-line bg-white p-1">
            {PERIODS.map((item) => (
              <button
                key={item.id}
                type="button"
                aria-pressed={period === item.id}
                onClick={() => setPeriod(item.id)}
                className={`rounded-md px-3 py-1.5 text-sm ${
                  period === item.id ? "bg-navy font-medium text-white" : "text-muted hover:bg-accent-soft"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
          <label className="flex items-center gap-2 text-sm">
            <span className="sr-only">Marketplace</span>
            <select
              value={marketplace}
              onChange={(event) => setMarketplace(event.target.value)}
              className="rounded-lg border border-line bg-white px-3 py-2 text-sm"
            >
              <option value="">All marketplaces</option>
              {MARKETPLACES.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {shown && (
        <div
          aria-busy={loading}
          className={`space-y-6 transition-opacity ${loading ? "opacity-50" : "opacity-100"}`}
        >
          {shown.totals.orders === 0 && shown.totals.cancelled_units + shown.totals.rto_units === 0 ? (
            <section className="rounded-xl border border-line bg-white p-6">
              <h3 className="font-semibold">No orders in this period</h3>
              <p className="mt-1 text-sm text-muted">Choose a longer period or another marketplace.</p>
            </section>
          ) : (
            <>
              <Kpis report={shown} />
              <MonthlyChart rows={shown.by_month} note={monthNote(shown)} />
              <div className="grid gap-6 lg:grid-cols-2">
                <MarketplaceTable rows={shown.by_marketplace} />
                <CategoryTable rows={shown.by_category} />
              </div>
              <TopProducts rows={shown.top_products} />
            </>
          )}
          <p className="text-xs text-muted">
            Net sales = sales after cancellations, RTO and refunds. Prices include GST. Returns count against the
            month of their order.
          </p>
        </div>
      )}
    </div>
  );
}
