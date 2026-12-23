"use client";

import { Panel } from "@/components/overview/charts";
import { ReportFrame } from "@/components/sales/sales-frame";
import { categoriesPath, type CategoryReport, type CategoryRow } from "@/lib/analytics";
import type { Organization } from "@/lib/api";
import { count, monthLabel, percent, percentCell, rupees, shortMonth, shortRupees } from "@/lib/format";

export function CategoryAnalytics({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  return (
    <ReportFrame<CategoryReport>
      title="Categories"
      organization={organization}
      onSignedOut={onSignedOut}
      path={categoriesPath}
      isEmpty={(report) => report.categories.length === 0}
    >
      {(report) => (
        <>
          <Highlights report={report} />
          <Trends report={report} />
          <Comparison rows={report.categories} />
        </>
      )}
    </ReportFrame>
  );
}

function signed(value: number | null): string {
  if (value === null) return "Not available";
  return `${value > 0 ? "▲ Up" : value < 0 ? "▼ Down" : "No change,"} ${Math.abs(value).toFixed(1)}%`;
}

/** The category that is largest on one measure, among those that qualify. */
function best(rows: CategoryRow[], value: (row: CategoryRow) => number | null): CategoryRow | null {
  let found: CategoryRow | null = null;
  for (const row of rows) {
    const v = value(row);
    if (v === null) continue;
    if (!found || v > (value(found) as number)) found = row;
  }
  return found;
}

function Highlights({ report }: { report: CategoryReport }) {
  const rows = report.categories;
  const largest = best(rows, (r) => r.net_sales);
  const growing = best(rows, (r) => r.growth);
  const margin = best(rows, (r) => (r.units_sold >= 10 ? r.gross_margin : null));
  const returns = best(rows, (r) => (r.delivered_units >= 20 ? r.return_rate : null));

  const tiles = [
    {
      label: "Largest",
      row: largest,
      value: largest && shortRupees(largest.net_sales),
      note: largest && `${percent(largest.share_of_net_sales)} of net sales`,
      colours: "bg-rust text-white",
    },
    {
      label: "Fastest growing",
      row: growing,
      value: growing && signed(growing.growth),
      note: growing && "Net sales vs the period before",
      colours: "bg-teal text-white",
    },
    {
      label: "Best gross margin",
      row: margin,
      value: margin && percent(margin.gross_margin),
      note: margin && "Among categories with 10+ units sold",
      colours: "bg-amber text-amber-ink",
    },
    {
      label: "Most returned",
      row: returns,
      value: returns && percent(returns.return_rate),
      note: returns && "Among categories with 20+ units delivered",
      colours: "bg-indigo text-white",
    },
  ];

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {tiles.map((tile, index) => (
        <section
          key={tile.label}
          className={`pop tile flex min-h-44 flex-col justify-between gap-4 rounded-[28px] p-6 ${tile.colours}`}
          style={{ animationDelay: `${index * 0.06}s` }}
        >
          <h2 className="text-[15px] font-medium opacity-90">{tile.label}</h2>
          {tile.row ? (
            <div>
              <p className="font-display text-2xl font-bold">{tile.row.category}</p>
              <p className="mt-1 font-semibold tabular-nums">{tile.value}</p>
              <p className="mt-0.5 text-sm opacity-90">{tile.note}</p>
            </div>
          ) : (
            <p className="text-sm">Not enough sales in this period to say.</p>
          )}
        </section>
      ))}
    </div>
  );
}

/** One small bar chart per category, all on the same scale, so they compare fairly. */
function Trends({ report }: { report: CategoryReport }) {
  const largest = Math.max(
    1,
    ...report.trend.flatMap((month) => Object.values(month.net_sales)),
  );
  const months = report.trend;
  const labelEvery = Math.ceil(months.length / 6);

  return (
    <Panel
      title="Net sales by month, per category"
      note={`Every chart uses the same scale: a full bar is ${shortRupees(largest)}. Hover a bar for its amount.`}
    >
      <ul className="grid gap-x-6 gap-y-6 sm:grid-cols-2 lg:grid-cols-5">
        {report.categories.map((category) => (
          <li key={category.category} className="min-w-0">
            <div className="flex items-baseline justify-between gap-2">
              <h3 className="truncate text-sm font-semibold">{category.category}</h3>
              <span className="text-xs text-muted tabular-nums">{shortRupees(category.net_sales)}</span>
            </div>
            <div className="mt-2 flex h-20 items-end gap-[3px] border-b border-line">
              {months.map((month) => {
                const value = month.net_sales[category.category] ?? 0;
                return (
                  <div
                    key={month.month}
                    title={`${monthLabel(month.month)}: ${rupees(value)}`}
                    className="flex-1 rounded-t-[3px] bg-indigo"
                    style={{ height: `${Math.max((value / largest) * 100, value > 0 ? 2 : 0)}%` }}
                  />
                );
              })}
            </div>
            <div className="mt-1 flex justify-between text-[11px] text-muted">
              {months
                .filter((_, i) => i % labelEvery === 0)
                .map((month) => (
                  <span key={month.month}>{shortMonth(month.month)}</span>
                ))}
            </div>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function Comparison({ rows }: { rows: CategoryRow[] }) {
  return (
    <Panel title="Compare categories" note="Gross margin: advertising and marketplace costs are not split by category.">
      <div className="relative overflow-x-auto">
        <table className="w-full min-w-[820px] text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 font-medium">Category</th>
              <th className="pb-2 pl-3 text-right font-medium">Net sales</th>
              <th className="pb-2 pl-3 text-right font-medium">Share</th>
              <th className="pb-2 pl-3 text-right font-medium">Growth</th>
              <th className="pb-2 pl-3 text-right font-medium">Gross profit</th>
              <th className="pb-2 pl-3 text-right font-medium">Gross margin</th>
              <th className="pb-2 pl-3 text-right font-medium">Units sold</th>
              <th className="pb-2 pl-3 text-right font-medium">Returns</th>
              <th className="pb-2 pl-3 text-right font-medium">RTO</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {rows.map((row) => (
              <tr key={row.category} className="border-t border-line">
                <td className="py-2.5 pr-3 font-medium">{row.category}</td>
                <td className="py-2.5 pl-3 text-right whitespace-nowrap">{rupees(row.net_sales)}</td>
                <td className="py-2.5 pl-3 text-right">{percentCell(row.share_of_net_sales)}</td>
                <td className="py-2.5 pl-3 text-right whitespace-nowrap">
                  {row.growth === null ? "–" : `${row.growth > 0 ? "+" : ""}${row.growth.toFixed(1)}%`}
                </td>
                <td className="py-2.5 pl-3 text-right whitespace-nowrap">{rupees(row.gross_profit)}</td>
                <td className="py-2.5 pl-3 text-right">{percentCell(row.gross_margin)}</td>
                <td className="py-2.5 pl-3 text-right">{count(row.units_sold)}</td>
                <td className="py-2.5 pl-3 text-right">{percentCell(row.return_rate)}</td>
                <td className="py-2.5 pl-3 text-right">{percentCell(row.rto_rate)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}
