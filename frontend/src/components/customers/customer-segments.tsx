"use client";

import { useMemo, useState } from "react";

import { CustomerTabs } from "@/components/customers/customer-tabs";
import { Panel } from "@/components/overview/charts";
import { ReportFrame } from "@/components/sales/sales-frame";
import {
  MARKETPLACES,
  segmentsPath,
  type SegmentName,
  type SegmentReport,
} from "@/lib/analytics";
import type { Organization } from "@/lib/api";
import { count, dayLabel, rupees, shortRupees } from "@/lib/format";

/** Each segment keeps one bento colour everywhere on the page. */
const COLOURS: Record<SegmentName, { tile: string; pill: string }> = {
  Champions: { tile: "bg-teal text-white", pill: "bg-teal text-white" },
  Loyal: { tile: "bg-indigo text-white", pill: "bg-indigo text-white" },
  Promising: {
    tile: "bg-amber text-amber-ink",
    pill: "bg-amber text-amber-ink",
  },
  "At risk": { tile: "bg-rust text-white", pill: "bg-rust text-white" },
  Hibernating: { tile: "bg-white", pill: "bg-[#c9d6ea] text-navy" },
};
const PAGE = 50;
const MARKETPLACE_NAMES = Object.fromEntries(
  MARKETPLACES.map((m) => [m.id, m.name]),
);

export function CustomerSegments({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  return (
    <div className="space-y-4">
      <CustomerTabs />
      <ReportFrame<SegmentReport>
        title="Customers"
        exportAs="customers"
        organization={organization}
        onSignedOut={onSignedOut}
        path={(id: string, _period, marketplace: string) =>
          segmentsPath(id, marketplace)
        }
        periods={false}
        heading={(report) => (
          <>
            On {dayLabel(report.reference_day)}{" "}
            <span className="block text-base font-medium text-muted sm:inline">
              {count(report.customers_count)} customers who bought
            </span>
          </>
        )}
        isEmpty={(report) => report.customers_count === 0}
        emptyText={{
          title: "No customer orders",
          hint: "Blinkit and Zepto purchase orders have no customer. Choose another marketplace.",
        }}
        footnote="Customer orders only: an order counts if at least one item was not cancelled or sent back. Frequency and net sales look at the 365 days up to the day shown. Customers are shown by their marketplace ID only."
      >
        {(report) => <Body report={report} />}
      </ReportFrame>
    </div>
  );
}

function Body({ report }: { report: SegmentReport }) {
  const [chosen, setChosen] = useState<SegmentName | null>(null);
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {report.segments.map((segment, index) => {
          const pressed = chosen === segment.name;
          return (
            <button
              key={segment.name}
              type="button"
              aria-pressed={pressed}
              onClick={() => setChosen(pressed ? null : segment.name)}
              className={`pop tile flex min-h-56 flex-col justify-between gap-3 rounded-[28px] p-5 text-left ${
                COLOURS[segment.name].tile
              } ${pressed ? "ring-4 ring-navy ring-offset-2 ring-offset-canvas" : ""}`}
              style={{ animationDelay: `${index * 0.06}s` }}
            >
              <span>
                <span className="block font-display text-xl font-semibold">
                  {segment.name}
                </span>
                <span className="mt-1 block text-sm opacity-90">
                  {segment.meaning}
                </span>
              </span>
              <span>
                <span className="block font-display text-4xl font-bold tabular-nums">
                  {count(segment.customers)}
                </span>
                <span className="block text-sm opacity-90">
                  {segment.share === null
                    ? ""
                    : `${segment.share.toFixed(1)}% · `}
                  {shortRupees(segment.net_sales_365)} in a year
                </span>
                <span className="mt-2 block text-xs font-semibold">
                  {segment.action}
                </span>
              </span>
            </button>
          );
        })}
      </div>
      <p className="-mt-2 text-xs text-muted">
        Click a segment to show only its customers in the table below.
      </p>

      <div className="grid gap-4 lg:grid-cols-5">
        <Rules report={report} />
        <Comparison report={report} />
      </div>

      <CustomerTable
        report={report}
        chosen={chosen}
        onClear={() => setChosen(null)}
      />
    </>
  );
}

function Rules({ report }: { report: SegmentReport }) {
  const recency = report.rules.recency_days;
  const frequency = report.rules.frequency_orders;
  const rLabels = [
    `0–${recency[0][0]}`,
    ...recency.slice(1).map(([d], i) => `${recency[i][0] + 1}–${d}`),
    `${recency.at(-1)![0] + 1}+`,
  ];
  const fLabels = [
    `${frequency[0][0]}+`,
    ...frequency
      .slice(1)
      .map(([o], i) =>
        frequency[i][0] - 1 === o ? `${o}` : `${o}–${frequency[i][0] - 1}`,
      ),
    `0–${frequency.at(-1)![0] - 1}`,
  ];
  return (
    <Panel
      title="How segments are decided"
      note="Fixed rules, so you can always see why a customer is where it is."
      className="lg:col-span-2"
    >
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 text-left font-medium">Score</th>
              {[5, 4, 3, 2, 1].map((s) => (
                <th key={s} className="pb-2 pl-2 text-right font-medium">
                  {s}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="tabular-nums">
            <tr className="border-t border-line">
              <td className="py-2 pr-2">Days since last order</td>
              {rLabels.map((label) => (
                <td key={label} className="py-2 pl-2 text-right">
                  {label}
                </td>
              ))}
            </tr>
            <tr className="border-t border-line">
              <td className="py-2 pr-2">Orders in 365 days</td>
              {fLabels.map((label) => (
                <td key={label} className="py-2 pl-2 text-right">
                  {label}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      <ul className="mt-4 space-y-1.5 text-sm">
        {report.segments.map((segment) => (
          <li key={segment.name} className="flex gap-2">
            <span
              className={`h-fit rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap ${COLOURS[segment.name].pill}`}
            >
              {segment.name}
            </span>
            <span className="text-muted">{segment.rule}</span>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-muted">
        M (money): {report.rules.monetary.toLowerCase()}. Shown for each
        customer, not used in the rules.
      </p>
    </Panel>
  );
}

function Comparison({ report }: { report: SegmentReport }) {
  const km = report.kmeans;
  if (!km) {
    return (
      <Panel title="K-Means comparison" className="lg:col-span-3">
        <p className="text-sm text-muted">
          K-Means needs at least 50 customers, so it did not run.
        </p>
      </Panel>
    );
  }
  const names = report.segments.map((s) => s.name);
  const agreement =
    km.agreement_with_rules >= 0.6
      ? "closely"
      : km.agreement_with_rules >= 0.3
        ? "partly"
        : "only a little";
  return (
    <Panel
      title="K-Means comparison"
      note={`A computer grouping of the same customers, to compare with the rules. It found ${km.chosen_clusters} groups; they have no names, because K-Means gives no guaranteed meaning.`}
      className="lg:col-span-3"
    >
      <div className="overflow-x-auto">
        <table className="w-full min-w-[520px] text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 text-left font-medium">Group</th>
              <th className="pb-2 pl-2 text-right font-medium">Customers</th>
              <th className="pb-2 pl-2 text-right font-medium">
                Days since order
              </th>
              <th className="pb-2 pl-2 text-right font-medium">Orders</th>
              <th className="pb-2 pl-2 text-right font-medium">Net sales</th>
              <th className="pb-2 pl-3 text-left font-medium">Mostly</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {km.clusters.map((cluster) => {
              const mix = names
                .map((name) => ({ name, n: cluster.segments[name] }))
                .filter((x) => x.n > 0)
                .sort((a, b) => b.n - a.n);
              return (
                <tr
                  key={cluster.cluster}
                  className="border-t border-line align-top"
                >
                  <td className="py-2 font-semibold">{cluster.cluster}</td>
                  <td className="py-2 pl-2 text-right">
                    {count(cluster.customers)}
                  </td>
                  <td className="py-2 pl-2 text-right">
                    {Math.round(cluster.average_recency_days)}
                  </td>
                  <td className="py-2 pl-2 text-right">
                    {cluster.average_orders_365.toFixed(1)}
                  </td>
                  <td className="py-2 pl-2 text-right">
                    {rupees(cluster.average_net_sales_365)}
                  </td>
                  <td className="py-2 pl-3">
                    <div
                      className="flex h-2.5 w-full min-w-28 overflow-hidden rounded-full"
                      aria-hidden="true"
                    >
                      {mix.map((x) => (
                        <span
                          key={x.name}
                          className={COLOURS[x.name].pill}
                          style={{
                            width: `${(x.n / cluster.customers) * 100}%`,
                          }}
                        />
                      ))}
                    </div>
                    <p className="mt-1 text-xs text-muted">
                      {mix
                        .slice(0, 2)
                        .map((x) => `${x.name} ${x.n}`)
                        .join(", ")}
                      {mix.length > 2 ? ", …" : ""}
                    </p>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-muted">
        Averages per customer over 365 days. The groups agree {agreement} with
        the rule segments (adjusted Rand index{" "}
        {km.agreement_with_rules.toFixed(2)}, where 1 means the same grouping).
        Tried 2–6 groups:{" "}
        {km.tried
          .map(
            (t) =>
              `${t.k}: silhouette ${t.silhouette.toFixed(2)}, stability ${t.stability.toFixed(2)}`,
          )
          .join(" · ")}
        .
      </p>
    </Panel>
  );
}

function CustomerTable({
  report,
  chosen,
  onClear,
}: {
  report: SegmentReport;
  chosen: SegmentName | null;
  onClear: () => void;
}) {
  const [search, setSearch] = useState("");
  const [shown, setShown] = useState(PAGE);
  const rows = useMemo(() => {
    const words = search.trim().toLowerCase();
    return report.customers.filter(
      (c) =>
        (!chosen || c.segment === chosen) &&
        (!words ||
          [c.customer, c.city ?? "", c.state ?? ""].some((v) =>
            v.toLowerCase().includes(words),
          )),
    );
  }, [report.customers, chosen, search]);

  return (
    <Panel
      title={chosen ? `${chosen} customers` : "All customers"}
      note="Largest net sales in the last 365 days first."
    >
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <label className="text-sm">
          <span className="sr-only">Search customers</span>
          <input
            type="search"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setShown(PAGE);
            }}
            placeholder="Search by customer ID or city"
            className="w-72 max-w-full rounded-full border border-line bg-canvas px-4 py-2.5 outline-none focus:border-accent focus:bg-white"
          />
        </label>
        {chosen && (
          <button
            type="button"
            onClick={onClear}
            className="rounded-full border border-line px-4 py-2.5 text-sm hover:bg-accent-soft"
          >
            Show all segments
          </button>
        )}
        <span className="text-sm text-muted">
          {count(rows.length)} customers
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[820px] text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 font-medium">Customer</th>
              <th className="pb-2 pl-3 font-medium">Segment</th>
              <th
                className="pb-2 pl-3 text-center font-medium"
                title="Recency, frequency and money scores, 1 to 5"
              >
                R · F · M
              </th>
              <th className="pb-2 pl-3 text-right font-medium">
                Days since order
              </th>
              <th className="pb-2 pl-3 text-right font-medium">
                Orders (365 days)
              </th>
              <th className="pb-2 pl-3 text-right font-medium">
                Net sales (365 days)
              </th>
              <th className="pb-2 pl-3 text-right font-medium">
                K-Means group
              </th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {rows.slice(0, shown).map((c) => (
              <tr key={c.customer} className="border-t border-line">
                <td className="py-2 pr-3">
                  <p className="font-medium">{c.customer}</p>
                  <p className="text-xs text-muted">
                    {MARKETPLACE_NAMES[c.marketplace_id] ?? c.marketplace_id}
                    {c.city ? ` · ${c.city}` : ""}
                  </p>
                </td>
                <td className="py-2 pl-3">
                  <span
                    className={`rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap ${COLOURS[c.segment].pill}`}
                  >
                    {c.segment}
                  </span>
                </td>
                <td className="py-2 pl-3 text-center">
                  {c.r} · {c.f} · {c.m}
                </td>
                <td className="py-2 pl-3 text-right">
                  {count(c.recency_days)}
                </td>
                <td className="py-2 pl-3 text-right">{count(c.orders_365)}</td>
                <td className="py-2 pl-3 text-right">
                  {rupees(c.net_sales_365)}
                </td>
                <td className="py-2 pl-3 text-right">{c.cluster ?? "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && (
        <p className="py-4 text-sm text-muted">No customers match.</p>
      )}
      {rows.length > shown && (
        <button
          type="button"
          onClick={() => setShown((n) => n + PAGE)}
          className="mt-4 rounded-full border border-line bg-white px-5 py-2.5 text-sm font-semibold hover:bg-accent-soft"
        >
          Show {Math.min(PAGE, rows.length - shown)} more
        </button>
      )}
    </Panel>
  );
}
