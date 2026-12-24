"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import type { ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Hoodie, Jacket, Kurta, TShirt } from "@/components/home/garments";
import { Panel } from "@/components/overview/charts";
import { ReportFrame } from "@/components/sales/sales-frame";
import { useFilterQuery } from "@/components/sales/use-sales-report";
import { productPath, type ProductDetail as Report, type QuickPeriod, type ScoreWeights } from "@/lib/analytics";
import type { Organization } from "@/lib/api";
import { count, dayLabel, monthLabel, percent, percentCell, rupees, shortMonth, shortRupees } from "@/lib/format";

const DRAWINGS: Record<string, () => ReactNode> = { Jackets: Jacket, Kurtas: Kurta, Hoodies: Hoodie, "T-Shirts": TShirt };
const PARTS: { key: keyof ScoreWeights; label: string }[] = [
  { key: "net_sales", label: "Net sales" },
  { key: "gross_margin", label: "Gross margin" },
  { key: "growth", label: "Growth" },
  { key: "return_rate", label: "Low returns" },
];

export function ProductDetail({ organization, onSignedOut }: { organization: Organization; onSignedOut: () => void }) {
  const params = useParams<{ style: string }>();
  const styleCode = decodeURIComponent(params.style ?? "");
  const back = useFilterQuery();

  return (
    <div className="space-y-4">
      <Link
        href={`/dashboard/products${back}`}
        className="inline-block rounded-full border border-line bg-white px-4 py-2 text-sm font-medium hover:bg-accent-soft"
      >
        ← All products
      </Link>
      <ReportFrame<Report>
        title="Product"
        organization={organization}
        onSignedOut={onSignedOut}
        path={(id: string, period: QuickPeriod, marketplace: string) => productPath(id, styleCode, period, marketplace)}
        isEmpty={(report) => report.totals.total_orders === 0}
      >
        {(report) => <Body report={report} />}
      </ReportFrame>
    </div>
  );
}

function signed(value: number | null): string {
  if (value === null) return "No earlier sales to compare";
  return `${value > 0 ? "▲ Up" : value < 0 ? "▼ Down" : "Same,"} ${Math.abs(value).toFixed(1)}% vs the period before`;
}

function Body({ report }: { report: Report }) {
  const { product, totals, score } = report;
  const Drawing = DRAWINGS[product.category];
  const ring = Math.min(totals.return_rate ?? 0, 100);

  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <section className="pop tile relative flex min-h-80 flex-col justify-between gap-6 overflow-hidden rounded-[28px] bg-rust p-8 text-white sm:col-span-2 lg:row-span-2">
          <div className="relative z-10 max-w-md">
            <p className="text-sm opacity-90">
              {product.style_code} · {product.category}
            </p>
            <h2 className="mt-1 font-display text-3xl font-bold">{product.product_name}</h2>
            <p className="mt-5 text-sm opacity-90">Net sales</p>
            <p className="font-display text-5xl font-bold tracking-tight tabular-nums">{shortRupees(totals.net_sales)}</p>
            <p className="mt-1 text-sm tabular-nums opacity-90">{rupees(totals.net_sales)}</p>
          </div>
          <p className="relative z-10 text-[15px] font-semibold">{signed(totals.growth)}</p>
          {Drawing && (
            <div aria-hidden="true" className="bob absolute right-6 bottom-4 hidden h-60 w-52 sm:block">
              <Drawing />
            </div>
          )}
        </section>

        <Tile colours="bg-indigo text-white" delay={0.06} label="Units sold" value={count(totals.units_sold)}>
          {percent(totals.cancellation_rate)} of customer orders cancelled
        </Tile>
        <Tile colours="bg-teal text-white" delay={0.12} label="Gross profit" value={shortRupees(totals.gross_profit)}>
          Gross margin {percent(totals.gross_margin)}
        </Tile>
        <Tile
          colours="bg-amber text-amber-ink"
          delay={0.18}
          label="After order costs"
          value={shortRupees(totals.after_order_costs)}
        >
          {percent(totals.after_order_costs_margin)} of net sales, after {shortRupees(totals.order_costs)} of commission,
          shipping and fees
        </Tile>
        <section className="pop tile flex min-h-44 items-center gap-5 rounded-[28px] bg-white p-6" style={{ animationDelay: "0.24s" }}>
          <svg viewBox="0 0 36 36" className="size-24 flex-none -rotate-90" aria-hidden="true">
            <circle cx="18" cy="18" r="15.9" fill="none" stroke="#e6ebf2" strokeWidth="4" />
            <circle cx="18" cy="18" r="15.9" fill="none" stroke="#a3401b" strokeWidth="4" strokeLinecap="round"
              strokeDasharray={`${ring} ${100 - ring}`} />
          </svg>
          <div>
            <h2 className="text-[15px] text-muted">Return rate</h2>
            <p className="mt-1 font-display text-4xl font-bold tabular-nums">{percent(totals.return_rate)}</p>
            <p className="mt-1 text-sm text-muted">
              {count(totals.returned_units)} of {count(totals.delivered_units)} delivered units · RTO{" "}
              {percent(totals.rto_rate)}
            </p>
          </div>
        </section>
      </div>

      <div className="grid gap-4 lg:grid-cols-4">
        <ScoreTile report={report} />
        <section className="pop min-w-0 rounded-[28px] bg-white p-6 lg:col-span-3">
          <h2 className="font-display text-xl font-semibold">Net sales by month</h2>
          <p className="mt-0.5 text-xs text-muted">Hover a bar to see units and gross margin.</p>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={report.by_month} margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
                <CartesianGrid vertical={false} stroke="#e6ebf2" />
                <XAxis dataKey="month" tickFormatter={shortMonth} tick={{ fill: "#52617a", fontSize: 12 }}
                  tickLine={false} axisLine={{ stroke: "#e6ebf2" }} interval="preserveStartEnd" minTickGap={12} />
                <YAxis tickFormatter={shortRupees} tick={{ fill: "#52617a", fontSize: 12 }} tickLine={false}
                  axisLine={false} width={64} />
                <Tooltip content={<MonthTip />} cursor={{ fill: "#eef3f9", radius: 12 }} />
                <Bar dataKey="net_sales" fill="#1f3b73" radius={[10, 10, 4, 4]} maxBarSize={48} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="By marketplace" note="After order costs: gross profit minus this product's commission, shipping and fees.">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-muted">
                <tr>
                  <th className="pb-2 font-medium">Marketplace</th>
                  <th className="pb-2 pl-3 text-right font-medium">Net sales</th>
                  <th className="pb-2 pl-3 text-right font-medium">After order costs</th>
                  <th className="pb-2 pl-3 text-right font-medium">Returns</th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {report.by_marketplace.map((row) => (
                  <tr key={row.marketplace_id} className="border-t border-line">
                    <td className="py-2 pr-3">{row.marketplace_name}</td>
                    <td className="py-2 pl-3 text-right">{rupees(row.net_sales)}</td>
                    <td className={`py-2 pl-3 text-right ${row.after_order_costs < 0 ? "text-red-700" : ""}`}>
                      {rupees(row.after_order_costs)}{" "}
                      <span className="text-xs text-muted">({percentCell(row.after_order_costs_margin)})</span>
                    </td>
                    <td className="py-2 pl-3 text-right">{percentCell(row.return_rate)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
        <Panel title="Stock" note={report.stock_date ? `As on ${dayLabel(report.stock_date)}.` : "No stock counts yet."}>
          <dl className="grid grid-cols-2 gap-4">
            <div className="rounded-2xl bg-canvas p-4">
              <dt className="text-sm text-muted">Units in stock</dt>
              <dd className="mt-1 font-display text-3xl font-bold tabular-nums">
                {report.stock_units === null ? "–" : count(report.stock_units)}
              </dd>
            </div>
            <div className="rounded-2xl bg-canvas p-4">
              <dt className="text-sm text-muted">Days of cover</dt>
              <dd className="mt-1 font-display text-3xl font-bold tabular-nums">
                {report.days_of_cover === null ? "–" : count(report.days_of_cover)}
              </dd>
              <dd className="text-xs text-muted">At this period&apos;s pace of sales</dd>
            </div>
          </dl>
        </Panel>
      </div>

      <Panel title="Sizes and colours" note="Each variant in this period. Cost is the one in force on the period's last day.">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-left text-sm">
            <thead className="text-xs text-muted">
              <tr>
                <th className="pb-2 font-medium">Variant</th>
                <th className="pb-2 pl-3 text-right font-medium">MRP</th>
                <th className="pb-2 pl-3 text-right font-medium">Cost</th>
                <th className="pb-2 pl-3 text-right font-medium">Units sold</th>
                <th className="pb-2 pl-3 text-right font-medium">Net sales</th>
                <th className="pb-2 pl-3 text-right font-medium">Gross margin</th>
                <th className="pb-2 pl-3 text-right font-medium">Returns</th>
                <th className="pb-2 pl-3 text-right font-medium">Stock</th>
                <th className="pb-2 pl-3 text-right font-medium">Days of cover</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {report.variants.map((v) => (
                <tr key={v.sku} className="border-t border-line">
                  <td className="py-2 pr-3">
                    <p>
                      {v.size} · {v.colour}
                    </p>
                    <p className="text-xs text-muted">{v.sku}</p>
                  </td>
                  <td className="py-2 pl-3 text-right">{rupees(v.mrp)}</td>
                  <td className="py-2 pl-3 text-right">{v.unit_cost === null ? "–" : rupees(v.unit_cost)}</td>
                  <td className="py-2 pl-3 text-right">{count(v.units_sold)}</td>
                  <td className="py-2 pl-3 text-right">{rupees(v.net_sales)}</td>
                  <td className="py-2 pl-3 text-right">{percentCell(v.gross_margin)}</td>
                  <td className="py-2 pl-3 text-right">{percentCell(v.return_rate)}</td>
                  <td className="py-2 pl-3 text-right">{v.stock_units === null ? "–" : count(v.stock_units)}</td>
                  <td className="py-2 pl-3 text-right">{v.days_of_cover === null ? "–" : count(v.days_of_cover)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
      <p className="text-xs text-muted">
        {score.value === null
          ? ""
          : `Score uses the default weights (${PARTS.map((p) => `${p.label} ${report.weights[p.key]}%`).join(", ")}).`}{" "}
        Advertising and costs not tied to an order are not split by product, so this page shows gross profit and profit
        after the product&apos;s own order costs, not net profit.
      </p>
    </>
  );
}

function Tile({
  colours,
  delay,
  label,
  value,
  children,
}: {
  colours: string;
  delay: number;
  label: string;
  value: string;
  children: ReactNode;
}) {
  return (
    <section
      className={`pop tile flex min-h-44 flex-col justify-between gap-4 rounded-[28px] p-6 ${colours}`}
      style={{ animationDelay: `${delay}s` }}
    >
      <h2 className="text-[15px] font-medium opacity-90">{label}</h2>
      <div>
        <p className="font-display text-4xl font-bold tabular-nums">{value}</p>
        <p className="mt-1.5 text-sm">{children}</p>
      </div>
    </section>
  );
}

function ScoreTile({ report }: { report: Report }) {
  const { score, weights } = report;
  return (
    <section className="pop min-w-0 rounded-[28px] bg-navy p-6 text-white">
      <h2 className="font-display text-xl font-semibold">Product score</h2>
      {score.value === null ? (
        <p className="mt-4 text-sm text-white/80">No sales in this period, so no score.</p>
      ) : (
        <>
          <p className="mt-3 font-display text-5xl font-bold tabular-nums">
            {Math.round(score.value)}
            <span className="text-xl font-medium text-white/70"> / 100</span>
          </p>
          <p className="mt-1 text-sm text-white/80">
            Rank {score.rank} of {score.out_of} products that sold
          </p>
          <ul className="mt-5 space-y-3">
            {PARTS.map((part) => {
              const value = score.breakdown[part.key];
              return (
                <li key={part.key}>
                  <div className="flex justify-between gap-3 text-sm">
                    <span>
                      {part.label} <span className="text-white/60">· weight {weights[part.key]}%</span>
                    </span>
                    <strong className="tabular-nums">{value === null ? "–" : Math.round(value)}</strong>
                  </div>
                  <div className="mt-1.5 h-1.5 rounded-full bg-white/15">
                    <div className="h-full rounded-full bg-amber" style={{ width: `${value ?? 0}%` }} />
                  </div>
                </li>
              );
            })}
          </ul>
          <p className="mt-4 text-xs text-white/70">
            Each part: how this product ranks among all products that sold, from 0 to 100.
            {score.parts_used < 4 && " “–” parts have no value, so the other weights count for more."}
          </p>
        </>
      )}
    </section>
  );
}

type MonthRow = Report["by_month"][number];

function MonthTip({ active, payload }: { active?: boolean; payload?: { payload: MonthRow }[] }) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="rounded-lg border border-line bg-white px-3 py-2 text-sm shadow-sm">
      <p className="font-medium">{monthLabel(row.month)}</p>
      <p className="tabular-nums">Net sales {rupees(row.net_sales)}</p>
      <p className="text-muted tabular-nums">
        {count(row.units_sold)} units · gross margin {percentCell(row.gross_margin)}
      </p>
    </div>
  );
}
