"use client";

import type { ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { COST_NAMES, type Numbers, type SalesReport } from "@/lib/analytics";
import { count, dayLabel, monthLabel, percentCell, rupees, shortMonth, shortRupees } from "@/lib/format";

const BAR = "#1f3b73";
const PROVISIONAL = "#a3401b";
const GRID = "#e6ebf2";
const AXIS_TEXT = "#52617a";

export function Panel({
  title,
  note,
  children,
  className = "",
}: {
  title: string;
  note?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`pop min-w-0 rounded-[28px] bg-white p-6 ${className}`}>
      <h2 className="font-display text-xl font-semibold">{title}</h2>
      {note && <p className="mt-0.5 text-xs text-muted">{note}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

function moneyOrDash(value: number | null): string {
  return value === null ? "–" : rupees(value);
}

// ------------------------------------------------------------ revenue to profit

/** Walks from what customers paid to what the business kept. */
export function RevenueToProfit({ report }: { report: SalesReport }) {
  const { totals } = report;
  const costs = Object.entries(totals.expenses_by_type).sort((a, b) => b[1] - a[1]);
  const rows: { label: string; value: number; kind: "start" | "minus" | "result" }[] = [
    { label: "Total revenue (customers paid, before returns)", value: totals.total_revenue, kind: "start" },
    { label: "Customer returns", value: totals.returns_value, kind: "minus" },
    { label: "RTO (sent back before delivery)", value: totals.rto_value, kind: "minus" },
    { label: "GST inside the price", value: totals.gst, kind: "minus" },
    { label: "Net sales", value: totals.net_sales, kind: "result" },
    { label: "Product cost of units sold", value: totals.product_cost, kind: "minus" },
    { label: "Gross profit", value: totals.gross_profit, kind: "result" },
    ...costs.map(([kind, value]) => ({ label: COST_NAMES[kind] ?? kind, value, kind: "minus" as const })),
  ];
  if (totals.net_profit !== null) rows.push({ label: "Net profit", value: totals.net_profit, kind: "result" });

  return (
    <Panel title="From revenue to profit" note="Every amount in this period, in the order it is taken off.">
      <table className="w-full text-sm">
        <tbody className="tabular-nums">
          {rows.map((row) => (
            <tr
              key={row.label}
              className={row.kind === "result" ? "border-t border-navy/30 font-semibold" : "text-navy/90"}
            >
              <td className="py-1.5 pr-3">{row.kind === "minus" ? <span className="pl-4">{row.label}</span> : row.label}</td>
              <td className="py-1.5 text-right whitespace-nowrap">
                {row.kind === "minus" ? `− ${rupees(row.value)}` : rupees(row.value)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

// ------------------------------------------------------------ monthly chart

type MonthRow = SalesReport["by_month"][number];

function MonthTip({ active, payload }: { active?: boolean; payload?: { payload: MonthRow }[] }) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="rounded-lg border border-line bg-white px-3 py-2 text-sm shadow-sm">
      <p className="font-medium">
        {monthLabel(row.month)}
        {row.provisional && <span className="font-normal text-muted"> · provisional</span>}
      </p>
      <p className="tabular-nums">Net sales {rupees(row.net_sales)}</p>
      <p className="tabular-nums">Net profit {moneyOrDash(row.net_profit)}</p>
      <p className="text-muted tabular-nums">
        {count(row.total_orders)} orders · {count(row.units_sold)} units
      </p>
    </div>
  );
}

/** Says when the first or last month is only partly inside the period. */
function partialMonths(report: SalesReport): string {
  const { start, end } = report.period;
  const lastDay = new Date(Date.UTC(Number(end.slice(0, 4)), Number(end.slice(5, 7)), 0)).getUTCDate();
  const notes = [];
  if (!start.endsWith("-01")) notes.push(`${monthLabel(start.slice(0, 7))} counts from ${dayLabel(start)}.`);
  if (Number(end.slice(8)) !== lastDay) notes.push(`${monthLabel(end.slice(0, 7))} counts up to ${dayLabel(end)}.`);
  const provisional = report.by_month.some((month) => month.provisional)
    ? "Rust bars are provisional: returns can still arrive."
    : "";
  return [...notes, provisional, "Hover a bar to see profit and orders."].filter(Boolean).join(" ");
}

export function MonthlyChart({ report, className }: { report: SalesReport; className?: string }) {
  return (
    <Panel title="Net sales by month" note={partialMonths(report)} className={className}>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={report.by_month} margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis
              dataKey="month"
              tickFormatter={shortMonth}
              tick={{ fill: AXIS_TEXT, fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: GRID }}
              interval="preserveStartEnd"
              minTickGap={12}
            />
            <YAxis
              tickFormatter={shortRupees}
              tick={{ fill: AXIS_TEXT, fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              width={64}
            />
            <Tooltip content={<MonthTip />} cursor={{ fill: "#eef3f9", radius: 12 }} />
            <Bar dataKey="net_sales" name="Net sales" radius={[10, 10, 4, 4]} maxBarSize={48} isAnimationActive={false}>
              {report.by_month.map((month) => (
                <Cell key={month.month} fill={month.provisional ? PROVISIONAL : BAR} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Panel>
  );
}

// ------------------------------------------------------------ tables

export function MonthTable({ rows }: { rows: MonthRow[] }) {
  return (
    <Panel title="Month by month" note="Provisional months can still change as returns arrive.">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 font-medium">Month</th>
              <th className="pb-2 pl-3 text-right font-medium">Net sales</th>
              <th className="pb-2 pl-3 text-right font-medium">Net profit</th>
              <th className="pb-2 pl-3 text-right font-medium">Margin</th>
              <th className="pb-2 pl-3 text-right font-medium">Orders</th>
              <th className="pb-2 pl-3 text-right font-medium">Units sold</th>
              <th className="pb-2 pl-3 text-right font-medium">Returns</th>
              <th className="pb-2 pl-3 text-right font-medium">Cancellations</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {rows.map((row) => (
              <tr key={row.month} className="border-t border-line">
                <td className="py-2 whitespace-nowrap">
                  {monthLabel(row.month)}
                  {row.provisional && <span className="ml-2 text-xs text-muted">provisional</span>}
                </td>
                <td className="py-2 pl-3 text-right">{rupees(row.net_sales)}</td>
                <td className="py-2 pl-3 text-right">{moneyOrDash(row.net_profit)}</td>
                <td className="py-2 pl-3 text-right">{percentCell(row.profit_margin)}</td>
                <td className="py-2 pl-3 text-right">{count(row.total_orders)}</td>
                <td className="py-2 pl-3 text-right">{count(row.units_sold)}</td>
                <td className="py-2 pl-3 text-right">{percentCell(row.return_rate)}</td>
                <td className="py-2 pl-3 text-right">{percentCell(row.cancellation_rate)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

/** A table whose net sales column also draws a bar, so it reads as a chart. */
function ShareTable({
  title,
  note,
  nameHeading,
  rows,
  profit,
}: {
  title: string;
  note: string;
  nameHeading: string;
  rows: { name: string; numbers: Numbers }[];
  profit: "net" | "gross";
}) {
  const largest = Math.max(...rows.map((row) => row.numbers.net_sales), 1);
  return (
    <Panel title={title} note={note}>
      {rows.length === 0 ? (
        <p className="text-sm text-muted">No sales in this period.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-muted">
              <tr>
                <th className="pb-2 font-medium">{nameHeading}</th>
                <th className="pb-2 pl-3 text-right font-medium sm:text-left">Net sales</th>
                <th className="pb-2 pl-3 text-right font-medium">
                  {profit === "net" ? "Profit margin" : "Gross margin"}
                </th>
                <th className="pb-2 pl-3 text-right font-medium">Returns</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {rows.map(({ name, numbers }) => (
                <tr key={name} className="border-t border-line">
                  <td className="py-2 pr-3 whitespace-nowrap">{name}</td>
                  <td className="py-2 pl-3 sm:w-1/2">
                    <div className="flex items-center gap-2">
                      <div className="hidden h-2.5 flex-1 sm:block">
                        <div
                          className="h-full rounded-r-[4px]"
                          style={{ width: `${Math.max((numbers.net_sales / largest) * 100, 0)}%`, background: BAR }}
                        />
                      </div>
                      <span className="ml-auto w-20 text-right whitespace-nowrap">
                        {shortRupees(numbers.net_sales)}
                      </span>
                    </div>
                  </td>
                  <td className="py-2 pl-3 text-right">
                    {percentCell(profit === "net" ? numbers.profit_margin : numbers.gross_margin)}
                  </td>
                  <td className="py-2 pl-3 text-right">{percentCell(numbers.return_rate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

export function MarketplaceTable({ report }: { report: SalesReport }) {
  const extra = report.costs_not_tied_to_a_marketplace;
  return (
    <ShareTable
      title="By marketplace"
      note={`Blinkit and Zepto are purchase orders from the platform.${
        extra > 0 ? ` ${rupees(extra)} of costs belong to no marketplace and are left out here.` : ""
      }`}
      nameHeading="Marketplace"
      profit="net"
      rows={report.by_marketplace.map((row) => ({ name: row.marketplace_name, numbers: row }))}
    />
  );
}

export function CategoryTable({ report }: { report: SalesReport }) {
  return (
    <ShareTable
      title="By category"
      note="Gross margin: advertising and marketplace costs are not split by category."
      nameHeading="Category"
      profit="gross"
      rows={report.by_category.map((row) => ({ name: row.category, numbers: row }))}
    />
  );
}

export function TopProducts({ rows }: { rows: SalesReport["top_products"] }) {
  return (
    <Panel title="Top 10 products" note="By net sales in this period.">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 font-medium">#</th>
              <th className="pb-2 font-medium">Product</th>
              <th className="pb-2 font-medium">Category</th>
              <th className="pb-2 pl-3 text-right font-medium">Units sold</th>
              <th className="pb-2 pl-3 text-right font-medium">Net sales</th>
              <th className="pb-2 pl-3 text-right font-medium">Gross profit</th>
              <th className="pb-2 pl-3 text-right font-medium">Returns</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {rows.map((row, index) => (
              <tr key={row.style_code} className="border-t border-line">
                <td className="py-2 pr-2 text-muted">{index + 1}</td>
                <td className="py-2 pr-3">
                  <p>{row.product_name}</p>
                  <p className="text-xs text-muted">{row.style_code}</p>
                </td>
                <td className="py-2 pr-3 whitespace-nowrap">{row.category}</td>
                <td className="py-2 pl-3 text-right">{count(row.units_sold)}</td>
                <td className="py-2 pl-3 text-right whitespace-nowrap">{rupees(row.net_sales)}</td>
                <td className="py-2 pl-3 text-right whitespace-nowrap">{rupees(row.gross_profit)}</td>
                <td className="py-2 pl-3 text-right">{percentCell(row.return_rate)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

/** The navy tile: the five categories with the largest net sales. */
export function TopCategories({ report, className = "" }: { report: SalesReport; className?: string }) {
  const rows = report.by_category.slice(0, 5);
  const largest = Math.max(...rows.map((row) => row.net_sales), 1);
  return (
    <section className={`pop min-w-0 rounded-[28px] bg-navy p-6 text-white ${className}`}>
      <h2 className="font-display text-xl font-semibold">Top categories</h2>
      <p className="mt-0.5 text-xs text-white/75">By net sales</p>
      <ol className="mt-5 space-y-4">
        {rows.map((row) => (
          <li key={row.category}>
            <div className="flex justify-between gap-3 text-sm">
              <span>{row.category}</span>
              <strong className="tabular-nums">{shortRupees(row.net_sales)}</strong>
            </div>
            <div className="mt-1.5 h-1.5 rounded-full bg-white/15">
              <div
                className="h-full rounded-full bg-amber"
                style={{ width: `${Math.max((row.net_sales / largest) * 100, 0)}%` }}
              />
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
