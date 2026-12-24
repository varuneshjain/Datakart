"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import {
  ForecastChart,
  ModelTable,
  share,
  type ChartPoint,
} from "@/components/forecast/forecast-chart";
import { ForecastTabs } from "@/components/forecast/forecast-tabs";
import { Panel } from "@/components/overview/charts";
import { ReportFrame } from "@/components/sales/sales-frame";
import {
  productForecastPath,
  type ProductForecastReport,
  type ProductForecastRow,
} from "@/lib/analytics";
import type { Organization } from "@/lib/api";
import { count, dayLabel } from "@/lib/format";

const PAGE = 50;
const STATUS = {
  forecast: { label: "Forecast", pill: "bg-teal text-white" },
  untested: { label: "Untested", pill: "bg-amber text-amber-ink" },
  insufficient_data: {
    label: "Insufficient data",
    pill: "bg-canvas text-muted border border-line",
  },
};

const units = (v: number) => (v < 10 ? v.toFixed(1) : count(Math.round(v)));
const shortDay = (day: string) =>
  dayLabel(day).split(" ").slice(0, 2).join(" ");
const weekLabel = (end: string) => `Week ending ${dayLabel(end)}`;

export function ProductForecast({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  return (
    <div className="space-y-4">
      <ForecastTabs />
      <ReportFrame<ProductForecastReport>
        title="Forecast · products"
        organization={organization}
        onSignedOut={onSignedOut}
        path={(id: string) => productForecastPath(id)}
        periods={false}
        marketplaces={false}
        loadingText="Testing the forecast models on every product… the first time takes several seconds."
        heading={(report) => (
          <>
            Units per product, next 4 weeks{" "}
            <span className="block text-base font-medium text-muted sm:inline">
              after{" "}
              {report.forecast
                ? dayLabel(report.forecast.last_week_end)
                : "the last day"}
            </span>
          </>
        )}
        isEmpty={(report) => report.forecast === null}
        emptyText={{
          title: "No customer orders to forecast",
          hint: "Product forecasts use customer orders.",
        }}
        footnote="Units from customer orders across all marketplaces, cancelled items left out, before returns. Stock is shared across marketplaces, so this page has no marketplace choice."
      >
        {(report) => <Body report={report} />}
      </ReportFrame>
    </div>
  );
}

function Body({ report }: { report: ProductForecastReport }) {
  const data = report.forecast!;
  const [chosen, setChosen] = useState<string>(
    data.products[0]?.style_code ?? "",
  );
  const product =
    data.products.find((p) => p.style_code === chosen) ?? data.products[0];
  const used = data.model.models.find((m) => m.key === data.model.chosen_model);
  const forecastable = data.products.filter((p) => p.next_4_weeks);
  const nextTotal = forecastable.reduce(
    (sum, p) => sum + p.next_4_weeks!.forecast,
    0,
  );

  return (
    <>
      {!data.stock_history_available && (
        <p className="rounded-2xl border border-amber bg-amber/30 px-5 py-3 text-sm text-amber-ink">
          <strong className="font-semibold">No daily stock history.</strong>{" "}
          Weeks when a product was sold out cannot be found, so they count as
          zero demand and the forecast may be too low.
        </p>
      )}
      {!data.model.tested && (
        <p className="rounded-2xl border border-amber bg-amber/30 px-5 py-3 text-sm text-amber-ink">
          <strong className="font-semibold">Untested forecasts.</strong>{" "}
          {data.model.why}
        </p>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <section className="pop tile flex min-h-44 flex-col justify-between gap-3 rounded-[28px] bg-rust p-6 text-white">
          <h2 className="text-[15px] font-medium opacity-90">
            Products with a forecast
          </h2>
          <div>
            <p className="font-display text-4xl font-bold tabular-nums">
              {count(forecastable.length)}
            </p>
            <p className="text-sm opacity-90">
              expected to sell {count(Math.round(nextTotal))} units in the next
              4 weeks
            </p>
          </div>
        </section>
        <section
          className="pop tile flex min-h-44 flex-col justify-between gap-3 rounded-[28px] bg-amber p-6 text-amber-ink"
          style={{ animationDelay: "0.06s" }}
        >
          <h2 className="text-[15px] font-medium">Insufficient data</h2>
          <div>
            <p className="font-display text-4xl font-bold tabular-nums">
              {count(data.counts.insufficient_data)}
            </p>
            <p className="text-sm">
              sell under {data.rules.min_units_per_week} unit a week or have
              under {data.rules.min_history_weeks} weeks of history: average
              rate only
            </p>
          </div>
        </section>
        <section
          className="pop tile flex min-h-44 flex-col justify-between gap-3 rounded-[28px] bg-teal p-6 text-white"
          style={{ animationDelay: "0.12s" }}
        >
          <h2 className="text-[15px] font-medium opacity-90">
            How close it got before
          </h2>
          {used && data.model.tested ? (
            <div>
              <p className="font-display text-4xl font-bold tabular-nums">
                ±{share(used.total_error)}
              </p>
              <p className="text-sm opacity-90">
                average miss on a product&apos;s 4-week total; the range held{" "}
                {share(used.coverage)} of weeks
              </p>
            </div>
          ) : (
            <p className="text-sm opacity-90">Not tested yet.</p>
          )}
        </section>
        <section
          className="pop flex min-h-44 flex-col justify-between gap-3 rounded-[28px] bg-navy p-6 text-white"
          style={{ animationDelay: "0.18s" }}
        >
          <h2 className="text-[15px] font-medium text-white/80">
            Model used for every product
          </h2>
          <div>
            <p className="font-display text-2xl font-bold">
              {used?.name ?? "8-week average"}
            </p>
            <p className="mt-1 text-sm text-white/80">
              {used?.kind === "candidate"
                ? "Beat the simple methods in backtests."
                : "A simple method: no model beat it clearly."}
            </p>
          </div>
        </section>
      </div>

      {product && <ProductChart product={product} />}
      <ProductTable
        products={data.products}
        chosen={product?.style_code}
        onChoose={setChosen}
      />

      <Panel
        title="How the product forecasts were tested"
        note={`${data.model.folds} backtests, 2 weeks apart. Each model forecast 4 weeks for every product that qualified then, using only earlier weeks. Errors are pooled across products and one model is chosen for all of them.`}
      >
        {data.model.tested ? (
          <>
            <ModelTable
              models={data.model.models}
              chosen={data.model.chosen_model}
              wapeLabel="Weekly error (WAPE)"
              totalLabel="4-week total off by"
            />
            <p className="mt-3 text-sm">{data.model.why}</p>
            <p className="mt-2 text-xs text-muted">
              Stockout weeks (sizes and colours in stock on under{" "}
              {Math.round(data.rules.in_stock_share * 100)}% of the days) are
              not scored, and a model sees them as the average of the 8 weeks
              before. One product sells a few units a week, so ranges are wide:
              that is honest, not a fault.
            </p>
          </>
        ) : (
          <p className="text-sm text-muted">{data.model.why}</p>
        )}
      </Panel>
    </>
  );
}

function ProductChart({ product }: { product: ProductForecastRow }) {
  const history: ChartPoint[] = product.history
    .filter((h) => h.units !== null)
    .map((h) => ({
      x: h.week_end,
      actual: h.units,
      forecast: null,
      range: null,
      stockout: h.stockout,
    }));
  const ahead: ChartPoint[] = product.forecast.map((w) => ({
    x: w.week_end,
    actual: null,
    forecast: w.forecast,
    range: w.low === null || w.high === null ? null : [w.low, w.high],
  }));
  const next = product.next_4_weeks;
  return (
    <Panel
      title={`${product.style_code} · ${product.product_name}`}
      note={`${product.category ?? "No category"} · last ${history.length} weeks, then the forecast. Hover for the numbers.`}
    >
      <div className="mb-4 flex flex-wrap gap-x-8 gap-y-2 text-sm">
        <p>
          <span className="text-muted">
            Average a week (last 26, in stock):{" "}
          </span>
          <strong className="tabular-nums">
            {units(product.average_per_week)}
          </strong>
        </p>
        <p>
          <span className="text-muted">Next 4 weeks: </span>
          <strong className="tabular-nums">
            {next ? `${count(Math.round(next.forecast))} units` : "no forecast"}
            {next && next.low !== null && next.high !== null
              ? ` (80% range ${count(Math.round(next.low))} – ${count(Math.round(next.high))})`
              : ""}
          </strong>
        </p>
        <p>
          <span className="text-muted">Stockout weeks (last 26): </span>
          <strong className="tabular-nums">{product.stockout_weeks}</strong>
        </p>
        <Link
          href={`/dashboard/products/${encodeURIComponent(product.style_code)}`}
          className="font-semibold text-indigo underline-offset-4 hover:underline"
        >
          Product page
        </Link>
      </div>
      {product.status === "insufficient_data" && (
        <p className="mb-3 rounded-2xl bg-canvas px-4 py-2.5 text-sm text-muted">
          Insufficient data: this product sells too little, or has too little
          history, for a forecast to mean anything. Its average rate is shown
          instead.
        </p>
      )}
      <ForecastChart
        points={[...history, ...ahead]}
        bars
        label={weekLabel}
        tick={shortDay}
        value={(v) => `${units(v)} units`}
        axis={(v) => count(Math.round(v))}
      />
    </Panel>
  );
}

function ProductTable({
  products,
  chosen,
  onChoose,
}: {
  products: ProductForecastRow[];
  chosen: string | undefined;
  onChoose: (style: string) => void;
}) {
  const [search, setSearch] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [shown, setShown] = useState(PAGE);
  const rows = useMemo(() => {
    const words = search.trim().toLowerCase();
    return products.filter(
      (p) =>
        (showAll || p.status !== "insufficient_data") &&
        (!words ||
          [p.style_code, p.product_name, p.category ?? ""].some((v) =>
            v.toLowerCase().includes(words),
          )),
    );
  }, [products, search, showAll]);

  return (
    <Panel
      title="Products"
      note="Highest forecast first. Click a product to see its chart."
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
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={showAll}
            onChange={(event) => setShowAll(event.target.checked)}
            className="size-4"
          />
          Show products with insufficient data
        </label>
        <span className="text-sm text-muted">
          {count(rows.length)} products
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[820px] text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 font-medium">Product</th>
              <th className="pb-2 pl-3 font-medium">Status</th>
              <th className="pb-2 pl-3 text-right font-medium">
                Average a week
              </th>
              <th className="pb-2 pl-3 text-right font-medium">
                Stockout weeks
              </th>
              <th className="pb-2 pl-3 text-right font-medium">Next 4 weeks</th>
              <th className="pb-2 pl-3 text-right font-medium">80% range</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {rows.slice(0, shown).map((p) => {
              const here = p.style_code === chosen;
              const next = p.next_4_weeks;
              return (
                <tr
                  key={p.style_code}
                  className={`border-t border-line ${here ? "bg-accent-soft" : ""}`}
                >
                  <td className="py-1.5 pr-3">
                    <button
                      type="button"
                      aria-pressed={here}
                      onClick={() => onChoose(p.style_code)}
                      className="rounded-lg px-1 py-1 text-left hover:underline"
                    >
                      <span className="block font-medium">{p.style_code}</span>
                      <span className="block text-xs text-muted">
                        {p.product_name}
                        {p.category ? ` · ${p.category}` : ""}
                      </span>
                    </button>
                  </td>
                  <td className="py-1.5 pl-3">
                    <span
                      className={`rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap ${STATUS[p.status].pill}`}
                    >
                      {STATUS[p.status].label}
                    </span>
                  </td>
                  <td className="py-1.5 pl-3 text-right">
                    {units(p.average_per_week)}
                  </td>
                  <td className="py-1.5 pl-3 text-right">{p.stockout_weeks}</td>
                  <td className="py-1.5 pl-3 text-right">
                    {next ? count(Math.round(next.forecast)) : "–"}
                  </td>
                  <td className="py-1.5 pl-3 text-right whitespace-nowrap">
                    {next && next.low !== null && next.high !== null
                      ? `${count(Math.round(next.low))} – ${count(Math.round(next.high))}`
                      : "–"}
                  </td>
                </tr>
              );
            })}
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
