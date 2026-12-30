"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Panel } from "@/components/overview/charts";
import { ProductTabs } from "@/components/products/product-tabs";
import { ReportFrame } from "@/components/sales/sales-frame";
import {
  pricingPath,
  type PriceSensitivity,
  type PricingReport,
  type PricingRow,
  type PricingStatus,
  type QuickPeriod,
} from "@/lib/analytics";
import type { Organization } from "@/lib/api";
import { count, dayLabel, rupees } from "@/lib/format";

const PAGE = 50;
const CHART_ROWS = 12;
const STATUS: Record<PricingStatus, { label: string; pill: string }> = {
  below_break_even: { label: "Below break-even", pill: "bg-rust text-white" },
  never_profitable: { label: "Never profitable", pill: "bg-rust text-white" },
  thin: { label: "Thin margin", pill: "bg-amber text-amber-ink" },
  ok: { label: "Healthy", pill: "bg-teal text-white" },
  cost_missing: {
    label: "Cost missing",
    pill: "bg-canvas text-muted border border-line",
  },
  too_few_sales: {
    label: "Too few sales",
    pill: "bg-canvas text-muted border border-line",
  },
};
const LOSS = "#a3401b";
const THIN = "#e0a526";
const HEALTHY = "#0f6b66";
const GRID = "#e6ebf2";
const AXIS_TEXT = "#52617a";

type Filter = "loss" | "thin" | "ok" | "clear" | null;

const share = (value: number | null) =>
  value === null ? "–" : `${(value * 100).toFixed(1)}%`;

/** Plain words for a price-sensitivity result. */
export function sensitivityText(s: PriceSensitivity): string {
  if (s.status === "not_enough_data")
    return "Not enough steady sales at different prices";
  if (
    s.status === "unclear" ||
    s.elasticity === null ||
    s.low === null ||
    s.high === null
  )
    return "No clear link between price and sales";
  // Units change for a 10% lower price, from the elasticity and its range.
  const change = (e: number) => Math.round((Math.pow(0.9, e) - 1) * 100);
  const [a, b] = [change(s.high), change(s.low)].sort((x, y) => x - y);
  const middle = change(s.elasticity);
  const word = middle >= 0 ? "more" : "fewer";
  return `10% lower price: about ${Math.abs(middle)}% ${word} units (range ${a}% to ${b}%)`;
}

export function PricingPage({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  return (
    <div className="space-y-4">
      <ProductTabs />
      <ReportFrame<PricingReport>
        title="Products · pricing"
        exportAs="pricing"
        organization={organization}
        onSignedOut={onSignedOut}
        path={(id: string, period: QuickPeriod, marketplace: string) =>
          pricingPath(id, period, marketplace)
        }
        heading={(report) => (
          <>
            Is each price covering its costs?{" "}
            <span className="block text-base font-medium text-muted sm:inline">
              {dayLabel(report.period.start)} to {dayLabel(report.period.end)}
            </span>
          </>
        )}
        isEmpty={(report) => report.products.every((p) => p.units === 0)}
        footnote="Profit here is before advertising and other costs not tied to an order item, which cannot be split by product without an assumption. There are no competitor prices, because there is no source for them."
      >
        {(report) => <Body report={report} />}
      </ReportFrame>
    </div>
  );
}

function Body({ report }: { report: PricingReport }) {
  const [filter, setFilter] = useState<Filter>(null);
  const c = report.counts;
  const clear = report.products.filter(
    (p) => p.sensitivity.status === "clear",
  ).length;
  const tiles: {
    id: Filter;
    title: string;
    value: number;
    note: string;
    tile: string;
  }[] = [
    {
      id: "loss",
      title: "Selling below break-even",
      value: c.below_break_even + c.never_profitable,
      note: "each unit loses money at today's average price",
      tile: "bg-rust text-white",
    },
    {
      id: "thin",
      title: "Thin margin",
      value: c.thin,
      note: `price can fall less than ${Math.round(report.rules.thin_headroom * 100)}% before a loss`,
      tile: "bg-amber text-amber-ink",
    },
    {
      id: "ok",
      title: "Healthy",
      value: c.ok,
      note: "room to discount before losing money",
      tile: "bg-teal text-white",
    },
    {
      id: "clear",
      title: "Price clearly moves sales",
      value: clear,
      note: `of ${count(report.products.length)} products, over the last ${report.rules.sensitivity_weeks} weeks`,
      tile: "bg-navy text-white",
    },
  ];

  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {tiles.map((t, index) => {
          const pressed = filter === t.id;
          return (
            <button
              key={t.title}
              type="button"
              aria-pressed={pressed}
              onClick={() => setFilter(pressed ? null : t.id)}
              className={`pop tile flex min-h-44 flex-col justify-between gap-3 rounded-[28px] p-6 text-left ${t.tile} ${
                pressed
                  ? "ring-4 ring-navy ring-offset-2 ring-offset-canvas"
                  : ""
              }`}
              style={{ animationDelay: `${index * 0.06}s` }}
            >
              <span className="text-[15px] font-medium opacity-90">
                {t.title}
              </span>
              <span>
                <span className="block font-display text-4xl font-bold tabular-nums">
                  {count(t.value)}
                </span>
                <span className="block text-sm opacity-90">{t.note}</span>
              </span>
            </button>
          );
        })}
      </div>
      <p className="-mt-2 text-xs text-muted">
        Click a tile to show only those products.
      </p>

      <HeadroomChart products={report.products} />
      <PricingTable
        report={report}
        filter={filter}
        onClear={() => setFilter(null)}
      />

      <Panel title="How these numbers are worked out">
        <div className="grid gap-4 text-sm lg:grid-cols-2">
          <ul className="list-disc space-y-1.5 pl-5">
            <li>
              <strong>Profit per unit</strong> = net sales − commission −
              product cost − other costs of the product&apos;s order items
              (shipping, fees, write-offs), divided by units ordered. It matches
              the Products page.
            </li>
            <li>
              <strong>Break-even price</strong>: the price at which that profit
              is zero. Returns, RTO, GST and commission are taken as the same
              share of the price; product cost and per-item costs stay the same.
            </li>
            <li>
              <strong>Room to cut</strong> = 1 − break-even ÷ average price.{" "}
              <strong>Largest discount</strong> = 1 − break-even ÷ list price
              (MRP).
            </li>
          </ul>
          <ul className="list-disc space-y-1.5 pl-5">
            <li>
              <strong>Price sensitivity</strong> uses weekly sales from{" "}
              {dayLabel(report.sensitivity_period.start)} to{" "}
              {dayLabel(report.sensitivity_period.end)}. It is shown only for
              products that sold steadily at {report.rules.min_price_levels} or
              more price levels, with a{" "}
              {Math.round(report.rules.confidence * 100)}% range.
            </li>
            <li>
              Most price changes come from sale events, when demand rises for
              other reasons too. The rest of the category&apos;s sales are used
              to allow for that, but only partly, so treat sensitivity as a
              rough guide.
            </li>
            <li>
              Products with fewer than {report.rules.min_units} units in the
              period get no break-even price.
            </li>
          </ul>
        </div>
      </Panel>
    </>
  );
}

function HeadroomChart({ products }: { products: PricingRow[] }) {
  const rows = products
    .filter((p) => p.headroom !== null)
    .sort((a, b) => a.headroom! - b.headroom!)
    .slice(0, CHART_ROWS)
    .map((p) => ({
      code: p.style_code,
      name: p.product_name,
      headroom: p.headroom! * 100,
      status: p.status,
    }));
  if (rows.length === 0) return null;
  const colour = (s: PricingStatus) =>
    s === "below_break_even" ? LOSS : s === "thin" ? THIN : HEALTHY;
  return (
    <Panel
      title="How far each price can fall before a loss"
      note={`The ${rows.length} products closest to break-even. Below 0: already losing money on each unit.`}
    >
      <div style={{ height: rows.length * 30 + 40 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={rows}
            layout="vertical"
            margin={{ top: 4, right: 24, bottom: 4, left: 8 }}
          >
            <CartesianGrid horizontal={false} stroke={GRID} />
            <XAxis
              type="number"
              tickFormatter={(v: number) => `${v}%`}
              tick={{ fill: AXIS_TEXT, fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: GRID }}
            />
            <YAxis
              type="category"
              dataKey="code"
              width={96}
              tick={{ fill: AXIS_TEXT, fontSize: 12 }}
              tickLine={false}
              axisLine={false}
            />
            <Tooltip
              cursor={{ fill: "#eef3f9" }}
              content={({ active, payload }) => {
                const row = payload?.[0]?.payload as
                  (typeof rows)[number] | undefined;
                if (!active || !row) return null;
                return (
                  <div className="rounded-lg border border-line bg-white px-3 py-2 text-sm shadow-sm">
                    <p className="font-medium">
                      {row.code} · {row.name}
                    </p>
                    <p className="tabular-nums">
                      {row.headroom < 0
                        ? `Price is ${Math.abs(row.headroom).toFixed(1)}% below break-even`
                        : `Price can fall ${row.headroom.toFixed(1)}% before a loss`}
                    </p>
                  </div>
                );
              }}
            />
            <ReferenceLine x={0} stroke={AXIS_TEXT} />
            <Bar
              dataKey="headroom"
              radius={[4, 4, 4, 4]}
              maxBarSize={18}
              isAnimationActive={false}
            >
              {rows.map((r) => (
                <Cell key={r.code} fill={colour(r.status)} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        {[
          ["Below break-even", LOSS],
          ["Thin margin", THIN],
          ["Healthy", HEALTHY],
        ].map(([label, fill]) => (
          <span key={label}>
            <span
              className="mr-1.5 inline-block size-3 rounded-sm align-middle"
              style={{ background: fill }}
            />
            {label}
          </span>
        ))}
      </p>
    </Panel>
  );
}

function matches(p: PricingRow, filter: Filter): boolean {
  if (filter === null) return true;
  if (filter === "loss")
    return p.status === "below_break_even" || p.status === "never_profitable";
  if (filter === "clear") return p.sensitivity.status === "clear";
  return p.status === filter;
}

function PricingTable({
  report,
  filter,
  onClear,
}: {
  report: PricingReport;
  filter: Filter;
  onClear: () => void;
}) {
  const [search, setSearch] = useState("");
  const [shown, setShown] = useState(PAGE);
  const rows = useMemo(() => {
    const words = search.trim().toLowerCase();
    return report.products.filter(
      (p) =>
        matches(p, filter) &&
        (!words ||
          [p.style_code, p.product_name, p.category].some((v) =>
            v.toLowerCase().includes(words),
          )),
    );
  }, [report.products, filter, search]);

  return (
    <Panel
      title="Every product"
      note="Closest to a loss first. Prices include GST."
    >
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <label className="text-sm">
          <span className="sr-only">Search products</span>
          <input
            type="search"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setShown(PAGE);
            }}
            placeholder="Search by code, name or category"
            className="w-72 max-w-full rounded-full border border-line bg-canvas px-4 py-2.5 outline-none focus:border-accent focus:bg-white"
          />
        </label>
        {filter !== null && (
          <button
            type="button"
            onClick={onClear}
            className="rounded-full border border-line px-4 py-2.5 text-sm hover:bg-accent-soft"
          >
            Show every product
          </button>
        )}
        <span className="text-sm text-muted">
          {count(rows.length)} products
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[1040px] text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 font-medium">Product</th>
              <th className="pb-2 pl-3 font-medium">Status</th>
              <th className="pb-2 pl-3 text-right font-medium">
                Average price
              </th>
              <th className="pb-2 pl-3 text-right font-medium">Break-even</th>
              <th className="pb-2 pl-3 text-right font-medium">Room to cut</th>
              <th className="pb-2 pl-3 text-right font-medium">Discount now</th>
              <th className="pb-2 pl-3 text-right font-medium">
                Largest discount
              </th>
              <th className="pb-2 pl-3 text-right font-medium">Margin</th>
              <th className="pb-2 pl-3 font-medium">Price sensitivity</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {rows.slice(0, shown).map((p) => (
              <tr key={p.style_code} className="border-t border-line align-top">
                <td className="py-2 pr-3">
                  <Link
                    href={`/dashboard/products/${encodeURIComponent(p.style_code)}`}
                    className="font-medium underline-offset-4 hover:underline"
                  >
                    {p.style_code}
                  </Link>
                  <p className="text-xs text-muted">
                    {p.product_name} · {p.category} · {count(p.units)} units
                  </p>
                </td>
                <td className="py-2 pl-3">
                  <span
                    className={`rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap ${STATUS[p.status].pill}`}
                  >
                    {STATUS[p.status].label}
                  </span>
                </td>
                <td className="py-2 pl-3 text-right">
                  {p.average_price === null ? "–" : rupees(p.average_price)}
                  {p.list_price !== null && (
                    <p className="text-xs text-muted">
                      MRP {rupees(p.list_price)}
                    </p>
                  )}
                </td>
                <td className="py-2 pl-3 text-right">
                  {p.break_even_price === null
                    ? "–"
                    : rupees(p.break_even_price)}
                </td>
                <td
                  className={`py-2 pl-3 text-right ${p.headroom !== null && p.headroom < 0 ? "font-semibold text-rust" : ""}`}
                >
                  {share(p.headroom)}
                </td>
                <td className="py-2 pl-3 text-right">{share(p.discount)}</td>
                <td className="py-2 pl-3 text-right">
                  {share(p.max_discount)}
                </td>
                <td className="py-2 pl-3 text-right">{share(p.margin)}</td>
                <td className="py-2 pl-3 text-xs">
                  {sensitivityText(p.sensitivity)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && (
        <p className="py-4 text-sm text-muted">No products match.</p>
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
