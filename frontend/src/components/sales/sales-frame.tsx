"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { ExportMenu, type ExportReport } from "@/components/sales/export-menu";
import { SalesFilters } from "@/components/sales/sales-filters";
import {
  useReport,
  useSalesFilters,
} from "@/components/sales/use-sales-report";
import { Alert } from "@/components/ui";
import {
  salesPath,
  type QuickPeriod,
  type ReportBase,
  type SalesReport,
} from "@/lib/analytics";
import type { Organization } from "@/lib/api";
import { dayLabel } from "@/lib/format";

const PERIOD_TITLES = {
  "30d": "Last 30 days",
  "90d": "Last 90 days",
  "12m": "Last 12 months",
  all: "All data",
};

type FrameProps = {
  title: string;
  organization: Organization;
  onSignedOut: () => void;
};

/** The Overview and Sales pages. */
export function SalesFrame({
  children,
  ...props
}: FrameProps & { children: (report: SalesReport) => ReactNode }) {
  return (
    <ReportFrame<SalesReport>
      {...props}
      path={salesPath}
      isEmpty={(report) => report.totals.total_orders === 0}
    >
      {children}
    </ReportFrame>
  );
}

/**
 * Everything around a report page: filters, the demo-data label and the four
 * states every data view has (loading, error with retry, empty, populated).
 */
export function ReportFrame<T extends ReportBase>({
  title,
  organization,
  onSignedOut,
  path,
  isEmpty,
  children,
  heading,
  periods = true,
  emptyText = {
    title: "No orders in this period",
    hint: "Choose a longer period or another marketplace.",
  },
  footnote,
  marketplaces = true,
  loadingText = "Loading sales…",
  exportAs,
}: FrameProps & {
  /** The API address for the chosen period and marketplace. */
  path: (
    organizationId: string,
    period: QuickPeriod,
    marketplace: string,
  ) => string;
  isEmpty: (report: T) => boolean;
  children: (report: T) => ReactNode;
  /** Replaces the period title, for pages that look at one day. */
  heading?: (report: T) => ReactNode;
  /** false hides the period buttons; the marketplace choice stays. */
  periods?: boolean;
  /** What to say when isEmpty is true. */
  emptyText?: { title: string; hint: string };
  /** Replaces the note under the page. */
  footnote?: ReactNode;
  /** false hides the marketplace choice. */
  marketplaces?: boolean;
  /** What to say while the first report loads. */
  loadingText?: string;
  /** Adds an Export menu that downloads this report with the page's filters. */
  exportAs?: ExportReport;
}) {
  const { period, marketplace, change } = useSalesFilters();
  const reportPath = path(organization.id, period, marketplace);
  const { report, loading, error, retry } = useReport<T>(
    reportPath,
    onSignedOut,
  );
  const canImport =
    organization.role === "owner" || organization.role === "admin";

  if (error && !report) {
    return <Failed message={error} onRetry={retry} />;
  }
  if (!report) {
    return (
      <p role="status" className="text-muted">
        {loadingText}
      </p>
    );
  }
  if (!report.data_range) {
    return (
      <section className="rounded-[28px] bg-white p-8">
        <h1 className="font-display text-2xl font-bold">No sales yet</h1>
        <p className="mt-1 text-muted">
          This page fills in from your orders. Upload your products first, then
          your orders.
        </p>
        {canImport ? (
          <Link
            href="/dashboard/import"
            className="mt-5 inline-block rounded-full bg-navy px-5 py-3 text-sm font-semibold text-white hover:bg-navy/90"
          >
            Import your data
          </Link>
        ) : (
          <p className="mt-3 text-sm text-muted">
            Ask an owner or admin of this business to import orders.
          </p>
        )}
      </section>
    );
  }

  const nothing = isEmpty(report);
  const openDays = report.provisional ? report.return_window_days : null;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-semibold tracking-wide text-muted uppercase">
            {title}
          </p>
          <h1 className="mt-1 font-display text-3xl font-bold sm:text-4xl">
            {heading ? (
              heading(report)
            ) : (
              <>
                {PERIOD_TITLES[report.period.quick ?? "90d"]}{" "}
                <span className="block text-base font-medium text-muted sm:inline">
                  {dayLabel(report.period.start)} –{" "}
                  {dayLabel(report.period.end)}
                </span>
              </>
            )}
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <SalesFilters
            period={period}
            marketplace={marketplace}
            onChange={change}
            periods={periods}
            marketplaces={marketplaces}
          />
          {exportAs && (
            <ExportMenu
              report={exportAs}
              pagePath={reportPath}
              organization={organization}
              onSignedOut={onSignedOut}
            />
          )}
        </div>
      </div>

      {report.is_demo && (
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
          <span className="rounded-full bg-amber/40 px-3 py-1.5 text-xs font-bold tracking-wide text-amber-ink">
            SYNTHETIC DEMO DATA
          </span>
          Made-up numbers for practice, not from a real marketplace. Data up to{" "}
          {dayLabel(report.data_range.last_day)}.
        </p>
      )}

      {error && <Failed message={error} onRetry={retry} />}

      <div
        aria-busy={loading}
        className={`space-y-6 transition-opacity ${loading ? "opacity-50" : ""}`}
      >
        {nothing ? (
          <section className="rounded-[28px] bg-white p-6">
            <h2 className="font-semibold">{emptyText.title}</h2>
            <p className="mt-1 text-sm text-muted">{emptyText.hint}</p>
          </section>
        ) : (
          <>
            {openDays !== null && periods && (
              <p className="rounded-2xl bg-white px-5 py-3 text-sm shadow-[0_1px_2px_rgb(18_40_76/0.06)]">
                <strong className="font-semibold">Provisional.</strong>{" "}
                Customers can still return orders from the last {openDays} days
                of data, so net sales and profit may still go down.
              </p>
            )}
            {children(report)}
          </>
        )}
        <p className="text-xs text-muted">
          {footnote ?? (
            <>
              Net sales = revenue after returns, RTO and GST. Returns, RTO and
              order costs count in the period of their order. Advertising and
              other costs not tied to an order count on the day they were spent.
            </>
          )}
        </p>
      </div>
    </div>
  );
}

function Failed({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <div className="max-w-md space-y-4">
      <Alert>{message}</Alert>
      <button
        type="button"
        onClick={onRetry}
        className="rounded-full border border-line bg-white px-5 py-2.5 text-sm font-semibold hover:bg-accent-soft"
      >
        Try again
      </button>
    </div>
  );
}
