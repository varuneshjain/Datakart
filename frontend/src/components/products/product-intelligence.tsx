"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { Panel } from "@/components/overview/charts";
import { ProductTabs } from "@/components/products/product-tabs";
import { ReportFrame } from "@/components/sales/sales-frame";
import { useFilterQuery } from "@/components/sales/use-sales-report";
import {
  DEFAULT_WEIGHTS,
  productsPath,
  type ProductReport,
  type ProductRow,
  type QuickPeriod,
  type ScoreWeights,
} from "@/lib/analytics";
import type { Organization } from "@/lib/api";
import {
  count,
  dayLabel,
  percentCell,
  rupees,
  shortRupees,
} from "@/lib/format";

const WEIGHT_NAMES: Record<keyof ScoreWeights, string> = {
  net_sales: "Net sales",
  gross_margin: "Gross margin",
  growth: "Growth",
  return_rate: "Low returns",
};

export function ProductIntelligence({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  // Sliders move `draft`; the report reloads once they have been still for a moment.
  const [draft, setDraft] = useState<ScoreWeights>(DEFAULT_WEIGHTS);
  const [weights, setWeights] = useState<ScoreWeights>(DEFAULT_WEIGHTS);
  useEffect(() => {
    // All four at 0 cannot make a score, so the last good weights stay.
    if (Object.values(draft).every((value) => value === 0)) return;
    const timer = setTimeout(() => setWeights(draft), 450);
    return () => clearTimeout(timer);
  }, [draft]);

  return (
    <div className="space-y-4">
      <ProductTabs />
      <ReportFrame<ProductReport>
        title="Products"
        exportAs="products"
        organization={organization}
        onSignedOut={onSignedOut}
        path={(id: string, period: QuickPeriod, marketplace: string) =>
          productsPath(id, period, marketplace, weights)
        }
        isEmpty={(report) =>
          report.products.every((product) => product.total_orders === 0)
        }
      >
        {(report) => (
          <>
            <Lists report={report} />
            <ScoreTable report={report} draft={draft} onDraft={setDraft} />
          </>
        )}
      </ReportFrame>
    </div>
  );
}

// ------------------------------------------------------------ the four lists

function Lists({ report }: { report: ProductReport }) {
  const filters = useFilterQuery();
  const byCode = new Map(
    report.products.map((product) => [product.style_code, product]),
  );
  const pick = (codes: string[]) =>
    codes.map((code) => byCode.get(code)).filter((p): p is ProductRow => !!p);
  const { thresholds: t } = report;

  const lists = [
    {
      title: "Best sellers",
      note: "Highest net sales",
      colours: "bg-rust text-white",
      rows: pick(report.lists.best_sellers),
      value: (p: ProductRow) => shortRupees(p.net_sales),
      empty: "No sales in this period.",
    },
    {
      title: "Slow movers",
      note: report.stock_date
        ? `Stock on ${dayLabel(report.stock_date)} that would last over ${t.slow_cover_days} days`
        : "Needs stock data",
      colours: "bg-indigo text-white",
      rows: pick(report.lists.slow_movers),
      value: (p: ProductRow) =>
        p.days_of_cover === null
          ? `${count(p.stock_units ?? 0)} left, no sales`
          : `${count(p.days_of_cover)} days`,
      empty: report.stock_date
        ? "Nothing is moving slowly."
        : "No stock has been recorded for this business yet.",
    },
    {
      title: "High margin",
      note: `Highest gross margin, ${t.min_units_for_margin}+ units sold`,
      colours: "bg-teal text-white",
      rows: pick(report.lists.high_margin),
      value: (p: ProductRow) => percentCell(p.gross_margin),
      empty: `No product sold ${t.min_units_for_margin} units in this period.`,
    },
    {
      title: "High return",
      note: `Highest return rate, ${t.min_delivered_for_returns}+ units delivered`,
      colours: "bg-amber text-amber-ink",
      rows: pick(report.lists.high_return),
      value: (p: ProductRow) => percentCell(p.return_rate),
      empty: `No product had ${t.min_delivered_for_returns} units delivered in this period.`,
    },
  ];

  return (
    <div className="grid gap-4 md:grid-cols-2">
      {lists.map((list, index) => (
        <section
          key={list.title}
          className={`pop tile min-w-0 rounded-[28px] p-6 ${list.colours}`}
          style={{ animationDelay: `${index * 0.06}s` }}
        >
          <h2 className="font-display text-xl font-semibold">{list.title}</h2>
          <p className="mt-0.5 text-sm opacity-85">{list.note}</p>
          {list.rows.length === 0 ? (
            <p className="mt-4 text-sm">{list.empty}</p>
          ) : (
            <ol className="mt-4 space-y-2.5">
              {list.rows.map((product, rank) => (
                <li
                  key={product.style_code}
                  className="flex items-baseline gap-3 text-sm"
                >
                  <span className="w-5 flex-none text-right opacity-75 tabular-nums">
                    {rank + 1}
                  </span>
                  <Link
                    href={`/dashboard/products/${encodeURIComponent(product.style_code)}${filters}`}
                    className="min-w-0 flex-1 truncate hover:underline"
                    title={`${product.product_name} · ${product.style_code}`}
                  >
                    {product.product_name}
                    <span className="ml-2 text-xs opacity-75">
                      {product.category}
                    </span>
                  </Link>
                  <strong className="flex-none tabular-nums">
                    {list.value(product)}
                  </strong>
                </li>
              ))}
            </ol>
          )}
        </section>
      ))}
    </div>
  );
}

// ------------------------------------------------------------ score table

type SortKey =
  | "score"
  | "net_sales"
  | "growth"
  | "gross_margin"
  | "return_rate"
  | "units_sold"
  | "days_of_cover";

const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "score", label: "Score" },
  { key: "net_sales", label: "Net sales" },
  { key: "growth", label: "Growth" },
  { key: "gross_margin", label: "Gross margin" },
  { key: "return_rate", label: "Returns" },
  { key: "units_sold", label: "Units sold" },
  { key: "days_of_cover", label: "Days of cover" },
];

function signed(value: number | null): string {
  if (value === null) return "–";
  return `${value > 0 ? "+" : ""}${value.toFixed(1)}%`;
}

function ScoreTable({
  report,
  draft,
  onDraft,
}: {
  report: ProductReport;
  draft: ScoreWeights;
  onDraft: (weights: ScoreWeights) => void;
}) {
  const [sort, setSort] = useState<{ key: SortKey; descending: boolean }>({
    key: "score",
    descending: true,
  });
  const filters = useFilterQuery();
  const total = Object.values(draft).reduce((sum, value) => sum + value, 0);

  const rows = useMemo(() => {
    const sorted = [...report.products];
    sorted.sort((a, b) => {
      const x = a[sort.key];
      const y = b[sort.key];
      // Empty values always go last, whichever way the column is sorted.
      if (x === null && y === null)
        return a.style_code.localeCompare(b.style_code);
      if (x === null) return 1;
      if (y === null) return -1;
      return sort.descending ? y - x : x - y;
    });
    return sorted;
  }, [report.products, sort]);

  return (
    <Panel
      title="Product score"
      note="Each part is the product's rank among products that sold in this period (0–100), weighted as you set below."
    >
      <fieldset className="grid gap-x-6 gap-y-4 rounded-2xl bg-canvas p-4 sm:grid-cols-2 lg:grid-cols-4">
        <legend className="sr-only">Score weights</legend>
        {(Object.keys(WEIGHT_NAMES) as (keyof ScoreWeights)[]).map((key) => (
          <label key={key} className="block text-sm">
            <span className="flex justify-between gap-2">
              <span className="font-medium">{WEIGHT_NAMES[key]}</span>
              <span className="tabular-nums text-muted">
                {draft[key]} ·{" "}
                {total > 0 ? Math.round((draft[key] / total) * 100) : 0}%
              </span>
            </span>
            <input
              type="range"
              min={0}
              max={100}
              step={5}
              value={draft[key]}
              onChange={(event) =>
                onDraft({ ...draft, [key]: Number(event.target.value) })
              }
              className="mt-2 w-full accent-navy"
            />
          </label>
        ))}
      </fieldset>
      <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-muted">
        {total === 0 ? (
          <p role="alert" className="font-semibold text-red-700">
            Set at least one weight above 0. The score below still uses the last
            weights.
          </p>
        ) : (
          <p>Percentages show each part&apos;s share of the score.</p>
        )}
        <button
          type="button"
          onClick={() => onDraft(DEFAULT_WEIGHTS)}
          className="rounded-full border border-line bg-white px-3 py-1.5 font-semibold text-navy hover:bg-accent-soft"
        >
          Reset to 40 / 30 / 15 / 15
        </button>
      </div>

      <div className="relative mt-5 max-h-[640px] overflow-auto">
        <table className="w-full min-w-[860px] text-left text-sm">
          <thead className="sticky top-0 z-10 bg-white text-xs text-muted">
            <tr>
              <th className="pb-2 font-medium">Product</th>
              {COLUMNS.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  aria-sort={
                    sort.key === column.key
                      ? sort.descending
                        ? "descending"
                        : "ascending"
                      : "none"
                  }
                  className="pb-2 pl-3 text-right font-medium"
                >
                  <button
                    type="button"
                    onClick={() =>
                      setSort((now) => ({
                        key: column.key,
                        descending:
                          now.key === column.key ? !now.descending : true,
                      }))
                    }
                    className={`rounded-full px-2 py-1 hover:bg-accent-soft ${
                      sort.key === column.key ? "font-semibold text-navy" : ""
                    }`}
                  >
                    {column.label}
                    {sort.key === column.key && (
                      <span aria-hidden="true">
                        {sort.descending ? " ↓" : " ↑"}
                      </span>
                    )}
                  </button>
                </th>
              ))}
              <th className="pb-2 pl-3 text-right font-medium">Stock</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {rows.map((p) => (
              <tr key={p.style_code} className="border-t border-line">
                <td className="py-2 pr-3">
                  <Link
                    href={`/dashboard/products/${encodeURIComponent(p.style_code)}${filters}`}
                    className="block max-w-64 truncate font-medium hover:underline"
                    title={p.product_name}
                  >
                    {p.product_name}
                  </Link>
                  <p className="text-xs text-muted">
                    {p.style_code} · {p.category}
                  </p>
                </td>
                <td className="py-2 pl-3">
                  {p.score === null ? (
                    <span
                      className="block text-right text-muted"
                      title="No sales in this period"
                    >
                      –
                    </span>
                  ) : (
                    <div
                      className="flex items-center justify-end gap-2"
                      title={`Uses ${p.score_parts} of 4 parts`}
                    >
                      <div className="hidden h-2 w-16 rounded-full bg-canvas sm:block">
                        <div
                          className="h-full rounded-full bg-indigo"
                          style={{ width: `${p.score}%` }}
                        />
                      </div>
                      <span className="w-9 text-right font-semibold">
                        {Math.round(p.score)}
                      </span>
                      {p.score_parts < 4 && (
                        <span
                          className="text-xs text-muted"
                          aria-label={`uses ${p.score_parts} of 4 parts`}
                        >
                          *
                        </span>
                      )}
                    </div>
                  )}
                </td>
                <td className="py-2 pl-3 text-right whitespace-nowrap">
                  {rupees(p.net_sales)}
                </td>
                <td className="py-2 pl-3 text-right">{signed(p.growth)}</td>
                <td className="py-2 pl-3 text-right">
                  {percentCell(p.gross_margin)}
                </td>
                <td className="py-2 pl-3 text-right">
                  {percentCell(p.return_rate)}
                </td>
                <td className="py-2 pl-3 text-right">{count(p.units_sold)}</td>
                <td className="py-2 pl-3 text-right">
                  {p.days_of_cover === null ? "–" : count(p.days_of_cover)}
                </td>
                <td className="py-2 pl-3 text-right">
                  {p.stock_units === null ? "–" : count(p.stock_units)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-muted">
        * Uses fewer than 4 parts: growth needs sales in the period before,
        returns need delivered units. “–” means not available.{" "}
        {report.stock_date && `Stock as on ${dayLabel(report.stock_date)}.`}
      </p>
    </Panel>
  );
}
