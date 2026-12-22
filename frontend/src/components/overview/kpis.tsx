import type { Numbers, SalesReport } from "@/lib/analytics";
import { count, dayLabel, rupees } from "@/lib/format";

type Card = {
  label: string;
  value: string;
  detail: string;
  now: number | null;
  before: number | null;
  /** Return rate: a rise is bad, and it changes in points, not percent. */
  lowerIsBetter?: boolean;
  points?: boolean;
};

function cards(now: Numbers, before: Numbers): Card[] {
  return [
    {
      label: "Net sales",
      value: rupees(now.net_sales),
      detail: `${rupees(now.gross_sales)} sold − ${rupees(now.refunds)} refunded`,
      now: now.net_sales,
      before: before.net_sales,
    },
    {
      label: "Orders",
      value: count(now.orders),
      detail: `${count(now.cancelled_units + now.rto_units)} units cancelled or RTO`,
      now: now.orders,
      before: before.orders,
    },
    {
      label: "Units sold",
      value: count(now.units),
      detail: "Cancelled and RTO units not counted",
      now: now.units,
      before: before.units,
    },
    {
      label: "Average order value",
      value: now.average_order_value === null ? "–" : rupees(now.average_order_value),
      detail: "Sales before refunds ÷ orders",
      now: now.average_order_value,
      before: before.average_order_value,
    },
    {
      label: "Return rate",
      value: now.return_rate === null ? "–" : `${now.return_rate.toFixed(1)}%`,
      detail: `${count(now.returned_units)} of ${count(now.delivered_units)} delivered units`,
      now: now.return_rate,
      before: before.return_rate,
      lowerIsBetter: true,
      points: true,
    },
    {
      label: "Net sales without GST",
      value: rupees(now.net_sales_excl_gst),
      detail: `GST inside net sales: ${rupees(now.gst)}`,
      now: now.net_sales_excl_gst,
      before: before.net_sales_excl_gst,
    },
  ];
}

function Change({ card }: { card: Card }) {
  const { now, before } = card;
  if (now === null || before === null || (!card.points && before === 0)) {
    return <p className="text-xs text-muted">No earlier data to compare</p>;
  }
  const change = card.points ? now - before : ((now - before) / before) * 100;
  const rounded = Math.round(change * 10) / 10;
  if (rounded === 0) return <p className="text-xs text-muted">No change</p>;
  const up = rounded > 0;
  const good = up !== Boolean(card.lowerIsBetter);
  return (
    <p className={`text-xs font-medium ${good ? "text-green-700" : "text-red-700"}`}>
      <span aria-hidden="true">{up ? "▲" : "▼"}</span> {up ? "Up" : "Down"} {Math.abs(rounded).toFixed(1)}
      {card.points ? " points" : "%"}
    </p>
  );
}

export function Kpis({ report }: { report: SalesReport }) {
  const previous = `${dayLabel(report.previous_period.start)} – ${dayLabel(report.previous_period.end)}`;
  return (
    <section aria-label="Key numbers">
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {cards(report.totals, report.previous_totals).map((card) => (
          <li key={card.label} className="rounded-xl border border-line bg-white p-5">
            <p className="text-sm text-muted">{card.label}</p>
            <p className="mt-1 font-display text-2xl font-semibold tabular-nums">{card.value}</p>
            <div className="mt-2 space-y-0.5">
              <Change card={card} />
              <p className="text-xs text-muted">{card.detail}</p>
            </div>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-muted">Changes compare with {previous}, a period of the same length.</p>
    </section>
  );
}
