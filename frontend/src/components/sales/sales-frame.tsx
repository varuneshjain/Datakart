"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { SalesFilters } from "@/components/sales/sales-filters";
import { useSalesFilters, useSalesReport } from "@/components/sales/use-sales-report";
import { Alert } from "@/components/ui";
import type { SalesReport } from "@/lib/analytics";
import type { Organization } from "@/lib/api";
import { dayLabel } from "@/lib/format";

/**
 * Everything around a sales page: filters, the demo-data label and the four
 * states every data view has (loading, error with retry, empty, populated).
 */
export function SalesFrame({
  title,
  organization,
  onSignedOut,
  children,
}: {
  title: string;
  organization: Organization;
  onSignedOut: () => void;
  children: (report: SalesReport) => ReactNode;
}) {
  const { period, marketplace, change } = useSalesFilters();
  const { report, loading, error, retry } = useSalesReport(organization.id, period, marketplace, onSignedOut);
  const canImport = organization.role === "owner" || organization.role === "admin";

  if (error && !report) {
    return <Failed message={error} onRetry={retry} />;
  }
  if (!report) {
    return (
      <p role="status" className="text-muted">
        Loading sales…
      </p>
    );
  }
  if (!report.data_range) {
    return (
      <section className="rounded-xl border border-line bg-white p-6">
        <h2 className="text-lg font-semibold">No sales yet</h2>
        <p className="mt-1 text-muted">
          This page fills in from your orders. Upload your products first, then your orders.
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

  const nothing = report.totals.total_orders === 0;
  return (
    <div className="space-y-6">
      {report.is_demo && (
        <p className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <strong className="font-semibold tracking-wide">SYNTHETIC DEMO DATA</strong> · These numbers are made
          up for practice. They do not come from a real marketplace.
        </p>
      )}

      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold">{title}</h2>
          <p className="mt-1 text-sm text-muted">
            {dayLabel(report.period.start)} – {dayLabel(report.period.end)} · data up to{" "}
            {dayLabel(report.data_range.last_day)}
          </p>
        </div>
        <SalesFilters period={period} marketplace={marketplace} onChange={change} />
      </div>

      {error && <Failed message={error} onRetry={retry} />}

      <div aria-busy={loading} className={`space-y-6 transition-opacity ${loading ? "opacity-50" : ""}`}>
        {nothing ? (
          <section className="rounded-xl border border-line bg-white p-6">
            <h3 className="font-semibold">No orders in this period</h3>
            <p className="mt-1 text-sm text-muted">Choose a longer period or another marketplace.</p>
          </section>
        ) : (
          <>
            {report.provisional && (
              <p className="rounded-lg border border-line bg-white px-4 py-3 text-sm">
                <strong className="font-semibold">Provisional.</strong> Customers can still return orders from
                the last {report.return_window_days} days of data, so net sales and profit may still go down.
              </p>
            )}
            {children(report)}
          </>
        )}
        <p className="text-xs text-muted">
          Net sales = revenue after returns, RTO and GST. Returns, RTO and order costs count in the period of
          their order. Advertising and other costs not tied to an order count on the day they were spent.
        </p>
      </div>
    </div>
  );
}

function Failed({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="max-w-md space-y-4">
      <Alert>{message}</Alert>
      <button
        type="button"
        onClick={onRetry}
        className="rounded-md border border-line bg-white px-4 py-2 text-sm font-medium hover:bg-accent-soft"
      >
        Try again
      </button>
    </div>
  );
}
