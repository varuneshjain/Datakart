import type { ReactNode } from "react";

import { Hoodie, Jacket, Kurta, TShirt } from "@/components/home/garments";
import type { SalesReport } from "@/lib/analytics";
import { count, dayLabel, percent, rupees, shortRupees } from "@/lib/format";

/** A drawing only where one matches the category exactly. */
const DRAWINGS: Record<string, () => ReactNode> = {
  Jackets: Jacket,
  Kurtas: Kurta,
  Hoodies: Hoodie,
  "T-Shirts": TShirt,
};

type Change = { text: string; good: boolean | null } | null;

/** "Up 81.2%" or "Down 3.1 points"; null when there is nothing to compare with. */
function change(now: number | null, before: number | null, points = false, lowerIsBetter = false): Change {
  if (now === null || before === null || (!points && before <= 0)) return null;
  const value = points ? now - before : ((now - before) / before) * 100;
  const rounded = Math.round(value * 10) / 10;
  if (rounded === 0) return { text: "Same as before", good: null };
  const up = rounded > 0;
  return {
    text: `${up ? "▲ Up" : "▼ Down"} ${Math.abs(rounded).toFixed(1)}${points ? " points" : "%"}`,
    good: up !== lowerIsBetter,
  };
}

function ChangeText({ value, tone }: { value: Change; tone: "on-colour" | "on-white" }) {
  if (!value) return <span className="opacity-80">No earlier period to compare</span>;
  if (tone === "on-colour" || value.good === null) return <strong className="font-semibold">{value.text}</strong>;
  return <strong className={value.good ? "text-green-700" : "text-red-700"}>{value.text}</strong>;
}

function Tile({
  className,
  delay,
  label,
  value,
  note,
}: {
  className: string;
  delay: number;
  label: string;
  value: string;
  note: ReactNode;
}) {
  return (
    <section
      className={`pop tile flex min-h-44 flex-col justify-between gap-4 rounded-[28px] p-6 ${className}`}
      style={{ animationDelay: `${delay}s` }}
    >
      <h2 className="text-[15px] font-medium opacity-90">{label}</h2>
      <div>
        <p className="font-display text-4xl font-bold tabular-nums">{value}</p>
        <p className="mt-1.5 text-sm">{note}</p>
      </div>
    </section>
  );
}

export function Kpis({ report }: { report: SalesReport }) {
  const { totals, previous_totals: before } = report;
  const top = report.by_category[0];
  const Drawing = top ? DRAWINGS[top.category] : undefined;
  const returnChange = change(totals.return_rate, before.return_rate, true, true);
  const ring = Math.min(totals.return_rate ?? 0, 100);
  const previous = `${dayLabel(report.previous_period.start)} – ${dayLabel(report.previous_period.end)}`;

  const more = [
    {
      label: "Average order value",
      value: totals.average_order_value === null ? "Not available" : rupees(totals.average_order_value),
      note: <ChangeText value={change(totals.average_order_value, before.average_order_value)} tone="on-white" />,
    },
    { label: "Total revenue", value: rupees(totals.total_revenue), note: "Before returns, RTO and GST" },
    { label: "Gross profit", value: rupees(totals.gross_profit), note: `Gross margin ${percent(totals.gross_margin)}` },
    { label: "RTO rate", value: percent(totals.rto_rate), note: `${count(totals.rto_units)} units sent back` },
    {
      label: "Stock turnover",
      value: totals.inventory_turnover === null ? "Not available" : `${totals.inventory_turnover.toFixed(1)}× a year`,
      note: report.marketplace ? "Needs all marketplaces" : "Cost of units sold ÷ stock",
    },
  ];

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <section className="pop tile relative flex min-h-80 flex-col justify-between gap-6 overflow-hidden rounded-[28px] bg-rust p-8 text-white sm:col-span-2 lg:row-span-2">
          <div className="relative z-10">
            <h2 className="text-base opacity-90">Net sales</h2>
            <p className="mt-2 font-display text-5xl font-bold tracking-tight tabular-nums sm:text-6xl">
              {shortRupees(totals.net_sales)}
            </p>
            <p className="mt-1 text-sm tabular-nums opacity-90">{rupees(totals.net_sales)}</p>
            <p className="mt-3 text-[15px]">
              <ChangeText value={change(totals.net_sales, before.net_sales)} tone="on-colour" /> vs the period before
            </p>
          </div>
          <p className="relative z-10 max-w-64 text-sm leading-relaxed opacity-90">
            After returns, RTO and GST.
            {top && ` ${top.category} sold the most: ${shortRupees(top.net_sales)}.`}
          </p>
          {Drawing && (
            <div aria-hidden="true" className="bob absolute right-6 bottom-4 hidden h-60 w-52 opacity-95 sm:block">
              <Drawing />
            </div>
          )}
        </section>

        <Tile
          className="bg-teal text-white"
          delay={0.06}
          label="Net profit"
          value={totals.net_profit === null ? "Not available" : shortRupees(totals.net_profit)}
          note={
            <>
              <ChangeText value={change(totals.net_profit, before.net_profit)} tone="on-colour" /> · margin{" "}
              {percent(totals.profit_margin)}
            </>
          }
        />
        <Tile
          className="bg-amber text-amber-ink"
          delay={0.12}
          label="Orders"
          value={count(totals.total_orders)}
          note={
            <>
              <ChangeText value={change(totals.total_orders, before.total_orders)} tone="on-colour" /> ·{" "}
              {percent(totals.cancellation_rate)} cancelled
            </>
          }
        />
        <Tile
          className="bg-indigo text-white"
          delay={0.18}
          label="Units sold"
          value={count(totals.units_sold)}
          note={
            <>
              <ChangeText value={change(totals.units_sold, before.units_sold)} tone="on-colour" /> · returns not counted
            </>
          }
        />
        <section
          className="pop tile flex min-h-44 items-center gap-5 rounded-[28px] bg-white p-6"
          style={{ animationDelay: "0.24s" }}
        >
          <svg viewBox="0 0 36 36" className="size-24 flex-none -rotate-90" aria-hidden="true">
            <circle cx="18" cy="18" r="15.9" fill="none" stroke="#e6ebf2" strokeWidth="4" />
            <circle
              cx="18"
              cy="18"
              r="15.9"
              fill="none"
              stroke="#a3401b"
              strokeWidth="4"
              strokeLinecap="round"
              strokeDasharray={`${ring} ${100 - ring}`}
            />
          </svg>
          <div>
            <h2 className="text-[15px] text-muted">Return rate</h2>
            <p className="mt-1 font-display text-4xl font-bold tabular-nums">{percent(totals.return_rate)}</p>
            <p className="mt-1 text-sm text-muted">
              <ChangeText value={returnChange} tone="on-white" />
              <br />
              {count(totals.returned_units)} of {count(totals.delivered_units)} delivered units
            </p>
          </div>
        </section>
      </div>

      <dl className="pop grid gap-x-6 gap-y-4 rounded-[28px] bg-white p-6 sm:grid-cols-3 lg:grid-cols-5" style={{ animationDelay: "0.3s" }}>
        {more.map((item) => (
          <div key={item.label}>
            <dt className="text-sm text-muted">{item.label}</dt>
            <dd className="mt-1 font-display text-xl font-semibold tabular-nums">{item.value}</dd>
            <dd className="mt-0.5 text-xs text-muted">{item.note}</dd>
          </div>
        ))}
      </dl>
      <p className="text-xs text-muted">Changes compare with {previous}, a period of the same length.</p>
    </div>
  );
}
