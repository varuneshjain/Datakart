"use client";

import Link from "next/link";
import { useMemo, useState, type FormEvent } from "react";

import { ForecastTabs } from "@/components/forecast/forecast-tabs";
import { Panel } from "@/components/overview/charts";
import { ReportFrame } from "@/components/sales/sales-frame";
import {
  DEFAULT_STOCK_SETTINGS,
  stockPath,
  type StockReport,
  type StockRow,
  type StockSettings,
  type StockStatus,
} from "@/lib/analytics";
import type { Organization } from "@/lib/api";
import { count, dayLabel, rupees, shortRupees } from "@/lib/format";

const PAGE = 50;
const STATUS: Record<StockStatus, { label: string; pill: string }> = {
  out_of_stock: { label: "Out of stock", pill: "bg-rust text-white" },
  reorder: { label: "Reorder now", pill: "bg-amber text-amber-ink" },
  overstock: { label: "Overstock", pill: "bg-teal text-white" },
  ok: { label: "OK", pill: "bg-canvas text-muted border border-line" },
  no_stock_data: {
    label: "No stock data",
    pill: "bg-canvas text-muted border border-line",
  },
};
type Filter = StockStatus | "sizes_out" | null;

const units = (v: number) => (v < 10 ? v.toFixed(1) : count(Math.round(v)));

export function StockPlan({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  const [settings, setSettings] = useState<StockSettings>(
    DEFAULT_STOCK_SETTINGS,
  );
  return (
    <div className="space-y-4">
      <ForecastTabs />
      <ReportFrame<StockReport>
        title="Forecast · stock and reorder"
        exportAs="stock"
        organization={organization}
        onSignedOut={onSignedOut}
        path={(id: string) => stockPath(id, settings)}
        periods={false}
        marketplaces={false}
        loadingText="Working out reorder points from the product forecasts… the first time takes several seconds."
        heading={() => "What to reorder, what is too much"}
        isEmpty={(report) =>
          report.inventory === null || report.inventory.products.length === 0
        }
        emptyText={{
          title: "No products to plan",
          hint: "Stock planning needs products and customer orders.",
        }}
        footnote="Stock: units on hand from your last stock import, all locations together, at the latest unit cost. Expected demand comes from the product forecast."
      >
        {(report) => (
          <Body report={report} settings={settings} onSettings={setSettings} />
        )}
      </ReportFrame>
    </div>
  );
}

function Body({
  report,
  settings,
  onSettings,
}: {
  report: StockReport;
  settings: StockSettings;
  onSettings: (s: StockSettings) => void;
}) {
  const data = report.inventory!;
  const [filter, setFilter] = useState<Filter>(null);
  const s = data.summary;
  const tiles: {
    id: Filter;
    title: string;
    value: number;
    note: string;
    tile: string;
  }[] = [
    {
      id: "out_of_stock",
      title: "Out of stock",
      value: s.out_of_stock.products,
      note: "products that still sell but have no units left",
      tile: "bg-rust text-white",
    },
    {
      id: "reorder",
      title: "Reorder now",
      value: s.reorder.products,
      note: "at or below their reorder point",
      tile: "bg-amber text-amber-ink",
    },
    {
      id: "overstock",
      title: "Overstock",
      value: s.overstock.products,
      note: `over ${data.settings.overstock_days} days of stock: ${shortRupees(s.overstock.excess_value)} at cost beyond that`,
      tile: "bg-teal text-white",
    },
    {
      id: "sizes_out",
      title: "A size or colour sold out",
      value: s.sizes_out.products,
      note: `products with stock overall but ${count(s.sizes_out.variants)} sizes or colours at zero`,
      tile: "bg-navy text-white",
    },
  ];

  return (
    <>
      <SettingsForm settings={settings} onApply={onSettings} />
      <p className="-mt-2 text-xs text-muted">
        Stock updated{" "}
        {data.stock_updated_at
          ? dayLabel(data.stock_updated_at.slice(0, 10))
          : "never"}
        . Demand forecast from {dayLabel(data.demand_from)}. If stock was
        counted on a different day from your last order, the numbers below may
        be off by the sales in between.
      </p>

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

      <StockTable
        rows={data.products}
        filter={filter}
        onClear={() => setFilter(null)}
      />

      <Panel title="How these numbers are worked out">
        <div className="grid gap-4 text-sm lg:grid-cols-2">
          <ul className="list-disc space-y-1.5 pl-5">
            <li>
              <strong>Safety stock</strong> = z × √(L × σd² + d² × σL²), with z
              = {data.settings.z.toFixed(2)} for {data.settings.service_level}%
              service.
            </li>
            <li>
              <strong>Reorder point</strong> = d × L + safety stock. Order when
              stock falls to it.
            </li>
            <li>
              d = expected units a day from the product forecast; σd = how much
              daily sales vary on in-stock days of the last 26 weeks; L ={" "}
              {data.settings.lead_time_days} ± {data.settings.lead_time_sd_days}{" "}
              days lead time.
            </li>
          </ul>
          <ul className="list-disc space-y-1.5 pl-5">
            <li>
              <strong>Slow sellers</strong> (no forecast): the formula is
              unreliable, so the reorder point is a simple minimum of twice the
              average demand over one lead time, at least 1 unit.
            </li>
            <li>
              <strong>Suggested order</strong> = reorder point + 4 weeks of
              demand − stock on hand.
            </li>
            <li>
              <strong>Overstock</strong>: more than{" "}
              {data.settings.overstock_days} days of stock at the expected rate,
              or stock with no sales in 26 weeks. The extra units are valued at
              their latest unit cost.
            </li>
          </ul>
        </div>
      </Panel>
    </>
  );
}

function SettingsForm({
  settings,
  onApply,
}: {
  settings: StockSettings;
  onApply: (s: StockSettings) => void;
}) {
  const [draft, setDraft] = useState(settings);
  const changed = JSON.stringify(draft) !== JSON.stringify(settings);
  const fields: {
    key: keyof StockSettings;
    label: string;
    min: number;
    max: number;
    step: number;
  }[] = [
    {
      key: "lead_time_days",
      label: "Lead time (days)",
      min: 1,
      max: 180,
      step: 1,
    },
    {
      key: "lead_time_sd_days",
      label: "Lead time varies by ± (days)",
      min: 0,
      max: 60,
      step: 1,
    },
    {
      key: "service_level",
      label: "Service level (%)",
      min: 80,
      max: 99.9,
      step: 0.1,
    },
    {
      key: "overstock_days",
      label: "Overstock after (days of stock)",
      min: 30,
      max: 365,
      step: 1,
    },
  ];

  function submit(event: FormEvent) {
    event.preventDefault();
    onApply(draft);
  }

  return (
    <form onSubmit={submit} className="rounded-[28px] bg-white p-5">
      <p className="text-sm">
        <strong className="font-semibold">Assumed lead time.</strong>{" "}
        <span className="text-muted">
          Your data does not say how long suppliers take, so 14 ± 4 days is
          assumed. Change it to match your suppliers. These settings are not
          saved yet; saving comes with business settings.
        </span>
      </p>
      <div className="mt-4 flex flex-wrap items-end gap-3">
        {fields.map((f) => (
          <label key={f.key} className="text-sm">
            <span className="mb-1 block text-xs text-muted">{f.label}</span>
            <input
              type="number"
              required
              min={f.min}
              max={f.max}
              step={f.step}
              value={draft[f.key]}
              onChange={(event) =>
                setDraft({ ...draft, [f.key]: Number(event.target.value) })
              }
              className="w-40 rounded-full border border-line bg-canvas px-4 py-2.5 tabular-nums outline-none focus:border-accent focus:bg-white"
            />
          </label>
        ))}
        <button
          type="submit"
          disabled={!changed}
          className="rounded-full bg-navy px-5 py-2.5 text-sm font-semibold text-white hover:bg-navy/90 disabled:opacity-40"
        >
          Apply
        </button>
        <button
          type="button"
          disabled={
            JSON.stringify(draft) === JSON.stringify(DEFAULT_STOCK_SETTINGS)
          }
          onClick={() => {
            setDraft(DEFAULT_STOCK_SETTINGS);
            onApply(DEFAULT_STOCK_SETTINGS);
          }}
          className="rounded-full border border-line px-5 py-2.5 text-sm hover:bg-accent-soft disabled:opacity-40"
        >
          Reset
        </button>
      </div>
    </form>
  );
}

function action(row: StockRow): string {
  if (row.suggested_order !== null)
    return `Order ${count(row.suggested_order)}`;
  if (
    row.excess_units !== null &&
    row.excess_value !== null &&
    row.excess_units > 0
  )
    return `${count(row.excess_units)} extra (${rupees(row.excess_value)})`;
  return "–";
}

function StockTable({
  rows,
  filter,
  onClear,
}: {
  rows: StockRow[];
  filter: Filter;
  onClear: () => void;
}) {
  const [search, setSearch] = useState("");
  const [shown, setShown] = useState(PAGE);
  const list = useMemo(() => {
    const words = search.trim().toLowerCase();
    return rows.filter(
      (r) =>
        (filter === null ||
          (filter === "sizes_out"
            ? r.variants_out.length > 0 &&
              r.status !== "out_of_stock" &&
              r.daily_demand > 0
            : r.status === filter)) &&
        (!words ||
          [r.style_code, r.product_name, r.category ?? ""].some((v) =>
            v.toLowerCase().includes(words),
          )),
    );
  }, [rows, filter, search]);

  return (
    <Panel
      title={
        filter === null
          ? "Every product"
          : filter === "sizes_out"
            ? "Products with a size or colour sold out"
            : STATUS[filter].label
      }
      note="Most urgent first: out of stock, then reorder, then overstock. Within each, the fastest sellers first."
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
          {count(list.length)} products
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[980px] text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 font-medium">Product</th>
              <th className="pb-2 pl-3 font-medium">Status</th>
              <th className="pb-2 pl-3 text-right font-medium">On hand</th>
              <th className="pb-2 pl-3 text-right font-medium">
                Expected a day
              </th>
              <th className="pb-2 pl-3 text-right font-medium">
                Days of stock
              </th>
              <th className="pb-2 pl-3 text-right font-medium">
                Reorder point
              </th>
              <th className="pb-2 pl-3 font-medium">Action</th>
              <th className="pb-2 pl-3 font-medium">Sold-out sizes</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {list.slice(0, shown).map((r) => (
              <tr key={r.style_code} className="border-t border-line align-top">
                <td className="py-2 pr-3">
                  <Link
                    href={`/dashboard/products/${encodeURIComponent(r.style_code)}`}
                    className="font-medium underline-offset-4 hover:underline"
                  >
                    {r.style_code}
                  </Link>
                  <p className="text-xs text-muted">
                    {r.product_name}
                    {r.category ? ` · ${r.category}` : ""}
                  </p>
                </td>
                <td className="py-2 pl-3">
                  <span
                    className={`rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap ${STATUS[r.status].pill}`}
                  >
                    {STATUS[r.status].label}
                  </span>
                  {r.runs_out_before_restock && r.status !== "out_of_stock" && (
                    <p className="mt-1 text-xs text-rust">
                      May run out before new stock arrives
                    </p>
                  )}
                </td>
                <td className="py-2 pl-3 text-right">{count(r.on_hand)}</td>
                <td className="py-2 pl-3 text-right">
                  {units(r.daily_demand)}
                </td>
                <td className="py-2 pl-3 text-right">
                  {r.days_of_cover === null
                    ? "No sales"
                    : count(Math.round(r.days_of_cover))}
                </td>
                <td className="py-2 pl-3 text-right">
                  {count(r.reorder_point)}
                  <p className="text-xs text-muted">
                    {r.method === "formula"
                      ? `safety ${count(r.safety_stock ?? 0)}`
                      : "slow seller minimum"}
                  </p>
                </td>
                <td className="py-2 pl-3 whitespace-nowrap">{action(r)}</td>
                <td className="py-2 pl-3 text-xs">
                  {r.variants_out.length ? r.variants_out.join(", ") : "–"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {list.length === 0 && (
        <p className="py-4 text-sm text-muted">No products match.</p>
      )}
      {list.length > shown && (
        <button
          type="button"
          onClick={() => setShown((n) => n + PAGE)}
          className="mt-4 rounded-full border border-line bg-white px-5 py-2.5 text-sm font-semibold hover:bg-accent-soft"
        >
          Show {Math.min(PAGE, list.length - shown)} more
        </button>
      )}
    </Panel>
  );
}
