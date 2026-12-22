"use client";

import type { ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { Numbers, SalesReport } from "@/lib/analytics";
import { count, monthLabel, rupees, shortMonth, shortRupees } from "@/lib/format";

const BAR = "#257de0";
const GRID = "#e6ebf2";
const AXIS_TEXT = "#52617a";

function Panel({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="min-w-0 rounded-xl border border-line bg-white p-5">
      <h3 className="font-semibold">{title}</h3>
      {note && <p className="mt-0.5 text-xs text-muted">{note}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

function returnRate(row: Numbers): string {
  return row.return_rate === null ? "–" : `${row.return_rate.toFixed(1)}%`;
}

type MonthRow = SalesReport["by_month"][number];

function MonthTip({ active, payload }: { active?: boolean; payload?: { payload: MonthRow }[] }) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="rounded-lg border border-line bg-white px-3 py-2 text-sm shadow-sm">
      <p className="font-medium">{monthLabel(row.month)}</p>
      <p className="tabular-nums">Net sales {rupees(row.net_sales)}</p>
      <p className="text-muted tabular-nums">
        {count(row.orders)} orders · {count(row.units)} units
      </p>
    </div>
  );
}

export function MonthlyChart({ rows, note }: { rows: MonthRow[]; note: string }) {
  return (
    <Panel title="Net sales by month" note={note}>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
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
            <Tooltip content={<MonthTip />} cursor={{ fill: "#eef3f9" }} />
            <Bar dataKey="net_sales" name="Net sales" fill={BAR} radius={[4, 4, 0, 0]} maxBarSize={44} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-muted hover:text-navy">Show as a table</summary>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[420px] text-left">
            <thead className="text-xs text-muted">
              <tr>
                <th className="py-1.5 font-medium">Month</th>
                <th className="py-1.5 text-right font-medium">Net sales</th>
                <th className="py-1.5 text-right font-medium">Orders</th>
                <th className="py-1.5 text-right font-medium">Units</th>
                <th className="py-1.5 text-right font-medium">Return rate</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {rows.map((row) => (
                <tr key={row.month} className="border-t border-line">
                  <td className="py-1.5">{monthLabel(row.month)}</td>
                  <td className="py-1.5 text-right">{rupees(row.net_sales)}</td>
                  <td className="py-1.5 text-right">{count(row.orders)}</td>
                  <td className="py-1.5 text-right">{count(row.units)}</td>
                  <td className="py-1.5 text-right">{returnRate(row)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </Panel>
  );
}

/** A table whose net sales column also draws a bar, so it can be read as a chart. */
function ShareTable({
  title,
  note,
  nameHeading,
  rows,
}: {
  title: string;
  note: string;
  nameHeading: string;
  rows: { name: string; numbers: Numbers }[];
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
                <th className="pb-2 pl-3 text-right font-medium">Units</th>
                <th className="pb-2 pl-3 text-right font-medium">Returns</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {rows.map(({ name, numbers }) => (
                <tr key={name} className="border-t border-line">
                  <td className="py-2 pr-3 whitespace-nowrap">{name}</td>
                  <td className="w-1/2 py-2 pr-3">
                    <div className="flex items-center gap-2">
                      <div className="hidden h-2.5 flex-1 sm:block">
                        <div
                          className="h-full rounded-r-[4px]"
                          style={{
                            width: `${Math.max((numbers.net_sales / largest) * 100, 0)}%`,
                            background: BAR,
                          }}
                        />
                      </div>
                      <span className="ml-auto w-20 text-right whitespace-nowrap">{shortRupees(numbers.net_sales)}</span>
                    </div>
                  </td>
                  <td className="py-2 pl-3 text-right">{count(numbers.units)}</td>
                  <td className="py-2 pl-3 text-right">{returnRate(numbers)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

export function MarketplaceTable({ rows }: { rows: SalesReport["by_marketplace"] }) {
  return (
    <ShareTable
      title="By marketplace"
      note="Blinkit and Zepto are purchase orders from the platform."
      nameHeading="Marketplace"
      rows={rows.map((row) => ({ name: row.marketplace_name, numbers: row }))}
    />
  );
}

export function CategoryTable({ rows }: { rows: SalesReport["by_category"] }) {
  return (
    <ShareTable
      title="By category"
      note="Largest net sales first."
      nameHeading="Category"
      rows={rows.map((row) => ({ name: row.category, numbers: row }))}
    />
  );
}

export function TopProducts({ rows }: { rows: SalesReport["top_products"] }) {
  return (
    <Panel title="Top 10 products" note="By net sales in this period.">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[620px] text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 font-medium">#</th>
              <th className="pb-2 font-medium">Product</th>
              <th className="pb-2 font-medium">Category</th>
              <th className="pb-2 pl-3 text-right font-medium">Units</th>
              <th className="pb-2 pl-3 text-right font-medium">Net sales</th>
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
                <td className="py-2 pl-3 text-right">{count(row.units)}</td>
                <td className="py-2 pl-3 text-right whitespace-nowrap">{rupees(row.net_sales)}</td>
                <td className="py-2 pl-3 text-right">{returnRate(row)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}
