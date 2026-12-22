import type { Numbers, SalesReport } from "@/lib/analytics";
import { count, dayLabel, percent, rupees } from "@/lib/format";

type Card = {
  label: string;
  value: string;
  detail: string;
  now: number | null;
  before: number | null;
  /** For rates a rise is shown in points, and for some a rise is bad. */
  lowerIsBetter?: boolean;
  points?: boolean;
};

function cards(now: SalesReport["totals"], before: Numbers): Card[] {
  return [
    {
      label: "Net sales",
      value: rupees(now.net_sales),
      detail: "After returns, RTO and GST",
      now: now.net_sales,
      before: before.net_sales,
    },
    {
      label: "Net profit",
      value: now.net_profit === null ? "Not available" : rupees(now.net_profit),
      detail: `Profit margin ${percent(now.profit_margin)}`,
      now: now.net_profit,
      before: before.net_profit,
    },
    {
      label: "Orders",
      value: count(now.total_orders),
      detail: `Cancellation rate ${percent(now.cancellation_rate)}`,
      now: now.total_orders,
      before: before.total_orders,
    },
    {
      label: "Units sold",
      value: count(now.units_sold),
      detail: "Cancelled, returned and RTO units not counted",
      now: now.units_sold,
      before: before.units_sold,
    },
    {
      label: "Average order value",
      value: now.average_order_value === null ? "Not available" : rupees(now.average_order_value),
      detail: "Customer orders only, not purchase orders",
      now: now.average_order_value,
      before: before.average_order_value,
    },
    {
      label: "Return rate",
      value: percent(now.return_rate),
      detail: `${count(now.returned_units)} of ${count(now.delivered_units)} delivered units`,
      now: now.return_rate,
      before: before.return_rate,
      lowerIsBetter: true,
      points: true,
    },
  ];
}

function Change({ card }: { card: Card }) {
  const { now, before } = card;
  if (now === null || before === null || (!card.points && before <= 0)) {
    return <p className="text-xs text-muted">No earlier period to compare</p>;
  }
  const change = card.points ? now - before : ((now - before) / before) * 100;
  const rounded = Math.round(change * 10) / 10;
  if (rounded === 0) return <p className="text-xs text-muted">Same as before</p>;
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
  const { totals } = report;
  const previous = `${dayLabel(report.previous_period.start)} – ${dayLabel(report.previous_period.end)}`;
  const small = [
    { label: "Total revenue", value: rupees(totals.total_revenue) },
    { label: "Gross profit", value: `${rupees(totals.gross_profit)} (${percent(totals.gross_margin)})` },
    { label: "RTO rate", value: percent(totals.rto_rate) },
    {
      label: "Stock turnover",
      value: totals.inventory_turnover === null ? "Not available" : `${totals.inventory_turnover.toFixed(1)}× a year`,
    },
  ];
  return (
    <section aria-label="Key numbers" className="space-y-4">
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {cards(totals, report.previous_totals).map((card) => (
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
      <dl className="grid gap-x-6 gap-y-3 rounded-xl border border-line bg-white p-5 sm:grid-cols-2 lg:grid-cols-4">
        {small.map((item) => (
          <div key={item.label}>
            <dt className="text-xs text-muted">{item.label}</dt>
            <dd className="mt-0.5 font-medium tabular-nums">{item.value}</dd>
          </div>
        ))}
      </dl>
      <p className="text-xs text-muted">
        Changes compare with {previous}, a period of the same length.
        {report.marketplace && " Stock turnover needs all marketplaces, because stock is shared."}
        {totals.cost_coverage !== null && totals.cost_coverage < 100 &&
          ` Product cost is known for ${percent(totals.cost_coverage)} of net sales, so profit covers only that part.`}
      </p>
    </section>
  );
}
