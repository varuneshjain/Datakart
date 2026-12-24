"use client";

import { useState } from "react";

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
  demandForecastPath,
  type DemandForecastReport,
  type ForecastMeasure,
  type SeriesForecast,
} from "@/lib/analytics";
import type { Organization } from "@/lib/api";
import { count, dayLabel, rupees, shortRupees } from "@/lib/format";

const TOTAL = "";
// Less than two years of data cannot teach a yearly season.
const TWO_YEARS = 730;

function formatters(measure: ForecastMeasure) {
  if (measure === "value")
    return { value: rupees, axis: shortRupees, unit: "" };
  return {
    value: (v: number) => (v < 10 ? v.toFixed(1) : count(Math.round(v))),
    axis: (v: number) => count(Math.round(v)),
    unit: " units",
  };
}

const shortDay = (day: string) =>
  dayLabel(day).split(" ").slice(0, 2).join(" ");

export function DemandForecast({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  const [measure, setMeasure] = useState<ForecastMeasure>("units");
  return (
    <div className="space-y-4">
      <ForecastTabs />
      <ReportFrame<DemandForecastReport>
        title="Forecast · demand"
        organization={organization}
        onSignedOut={onSignedOut}
        path={(id: string, _period, marketplace: string) =>
          demandForecastPath(id, marketplace, measure)
        }
        periods={false}
        loadingText="Testing the forecast models on your sales… the first time takes a few seconds."
        heading={(report) => (
          <>
            The next 30 days{" "}
            <span className="block text-base font-medium text-muted sm:inline">
              after{" "}
              {report.data_range
                ? dayLabel(report.data_range.last_day)
                : "the last day"}
            </span>
          </>
        )}
        isEmpty={(report) => report.forecast === null}
        emptyText={{
          title: "No customer orders to forecast",
          hint: "Forecasts use customer orders. Blinkit and Zepto purchase orders are left out, so choose another marketplace.",
        }}
        footnote="Demand: customer orders per day, cancelled items left out, before returns. Order value includes GST. Blinkit and Zepto purchase orders are left out because they are bulk and irregular."
      >
        {(report) => (
          <Body report={report} measure={measure} onMeasure={setMeasure} />
        )}
      </ReportFrame>
    </div>
  );
}

function Body({
  report,
  measure,
  onMeasure,
}: {
  report: DemandForecastReport;
  measure: ForecastMeasure;
  onMeasure: (m: ForecastMeasure) => void;
}) {
  const data = report.forecast!;
  const [chosen, setChosen] = useState(TOTAL);
  const series =
    chosen === TOTAL
      ? data.total
      : (data.categories.find((c) => c.category === chosen) ?? data.total);
  const name = chosen === TOTAL ? "Whole business" : chosen;
  // The page may show the other measure's report for a moment while the new one loads.
  const shownMeasure = data.measure;
  const f = formatters(shownMeasure);
  const days = report.data_range
    ? (Date.parse(report.data_range.last_day) -
        Date.parse(report.data_range.first_day)) /
        86_400_000 +
      1
    : 0;

  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <div
          role="group"
          aria-label="Measure"
          className="flex gap-1 rounded-full bg-white p-1"
        >
          {(["units", "value"] as const).map((m) => (
            <button
              key={m}
              type="button"
              aria-pressed={measure === m}
              onClick={() => onMeasure(m)}
              className={`rounded-full px-4 py-2 text-sm ${
                measure === m
                  ? "bg-navy font-semibold text-white"
                  : "hover:bg-accent-soft"
              }`}
            >
              {m === "units" ? "Units" : "Order value (₹)"}
            </button>
          ))}
        </div>
        <label className="text-sm">
          <span className="mr-2 text-muted">Show</span>
          <select
            value={chosen}
            onChange={(event) => setChosen(event.target.value)}
            className="rounded-full border border-line bg-white px-4 py-2.5 text-sm"
          >
            <option value={TOTAL}>Whole business</option>
            {data.categories.map((c) => (
              <option key={c.category} value={c.category}>
                {c.category}
              </option>
            ))}
          </select>
        </label>
      </div>

      <Tiles series={series} name={name} format={f} />

      {series.status === "not_tested" && (
        <p className="rounded-2xl border border-amber bg-amber/30 px-5 py-3 text-sm text-amber-ink">
          <strong className="font-semibold">Untested forecast.</strong>{" "}
          {series.why}
        </p>
      )}

      <Panel
        title={`${name}: daily ${shownMeasure === "units" ? "units" : "order value"}`}
        note={`Last ${series.history.length} days of actual demand, then the forecast. Hover for the numbers.`}
      >
        <ForecastChart
          points={points(series)}
          label={dayLabel}
          tick={shortDay}
          value={(v) => `${f.value(v)}${f.unit}`}
          axis={f.axis}
        />
        {days < TWO_YEARS && (
          <p className="mt-3 text-xs text-muted">
            The data covers {Math.round(days / 30.4)} months, less than two
            years, so the models cannot learn yearly seasons. A festive peak or
            the quieter month after it will not be in the forecast.
          </p>
        )}
      </Panel>

      <CategoryTable
        report={report}
        chosen={chosen}
        onChoose={setChosen}
        format={f}
      />

      <Panel
        title={`How the forecast was tested: ${name}`}
        note={
          series.status === "tested"
            ? `${series.folds} backtests, 14 days apart, from ${dayLabel(series.first_test_day!)}. Each model forecast 30 days using only earlier days, then was compared with what really sold.`
            : "Not enough history for backtests yet."
        }
      >
        {series.status === "tested" ? (
          <>
            <ModelTable
              models={series.models}
              chosen={series.chosen_model}
              wapeLabel="Daily error (WAPE)"
              totalLabel="30-day total off by"
            />
            <p className="mt-3 text-sm">{series.why}</p>
            <p className="mt-2 text-xs text-muted">
              Lower is better for the errors. A candidate is used only if its
              WAPE is at least 1 point lower than the best baseline&apos;s and
              its MASE is lower too. &quot;80% range held&quot; checks each
              later backtest against a range built only from earlier ones: close
              to 80% means the range can be trusted. One category sells only a
              few units a day, so its daily error is large; the 30-day total is
              the number to plan with.
            </p>
          </>
        ) : (
          <p className="text-sm text-muted">{series.why}</p>
        )}
      </Panel>
    </>
  );
}

function points(series: SeriesForecast): ChartPoint[] {
  const history: ChartPoint[] = series.history.map((h) => ({
    x: h.day,
    actual: h.actual,
    forecast: null,
    range: null,
  }));
  const last = history.at(-1);
  if (last) {
    // Join the forecast line and band to the last actual day.
    last.forecast = last.actual;
    last.range = [last.actual!, last.actual!];
  }
  const ahead: ChartPoint[] = series.forecast.map((d) => ({
    x: d.day,
    actual: null,
    forecast: d.forecast,
    range: d.low === null || d.high === null ? null : [d.low, d.high],
  }));
  return [...history, ...ahead];
}

function Tiles({
  series,
  name,
  format,
}: {
  series: SeriesForecast;
  name: string;
  format: ReturnType<typeof formatters>;
}) {
  const next = series.next_30_days;
  const last30 = series.history
    .slice(-30)
    .reduce((sum, h) => sum + h.actual, 0);
  const change = last30 > 0 ? ((next.forecast - last30) / last30) * 100 : null;
  const used = series.models.find((m) => m.key === series.chosen_model);
  const total = (v: number) =>
    format.unit ? `${count(Math.round(v))}` : shortRupees(v);
  const above = next.low !== null && next.low > next.forecast;
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <section className="pop tile flex min-h-44 flex-col justify-between gap-3 rounded-[28px] bg-rust p-6 text-white">
          <h2 className="text-[15px] font-medium opacity-90">
            Next 30 days · {name}
          </h2>
          <div>
            <p className="font-display text-4xl font-bold tabular-nums">
              {total(next.forecast)}
              <span className="text-lg font-semibold">{format.unit}</span>
            </p>
            <p className="text-sm opacity-90">
              {next.low === null || next.high === null
                ? "No range: untested"
                : `80% range ${total(next.low)} – ${total(next.high)}`}
            </p>
          </div>
        </section>
        <section
          className="pop tile flex min-h-44 flex-col justify-between gap-3 rounded-[28px] bg-amber p-6 text-amber-ink"
          style={{ animationDelay: "0.06s" }}
        >
          <h2 className="text-[15px] font-medium">Last 30 days, actual</h2>
          <div>
            <p className="font-display text-4xl font-bold tabular-nums">
              {total(last30)}
              <span className="text-lg font-semibold">{format.unit}</span>
            </p>
            <p className="text-sm">
              {change === null
                ? "No sales to compare with"
                : `The forecast is ${Math.abs(change).toFixed(0)}% ${change >= 0 ? "higher" : "lower"}`}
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
          {used ? (
            <div>
              <p className="font-display text-4xl font-bold tabular-nums">
                ±{share(used.total_error)}
              </p>
              <p className="text-sm opacity-90">
                average miss on the 30-day total in {series.folds} backtests;
                the range held {share(used.coverage)} of days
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
          <h2 className="text-[15px] font-medium text-white/80">Model used</h2>
          <div>
            <p className="font-display text-2xl font-bold">
              {used?.name ?? "28-day average"}
            </p>
            <p className="mt-1 text-sm text-white/80">
              {used?.kind === "candidate"
                ? "Beat the simple methods in backtests."
                : "A simple method: no model beat it clearly."}
            </p>
          </div>
        </section>
      </div>
      {above && (
        <p className="-mt-2 text-xs text-muted">
          Past forecasts here were usually too low, so the likely range sits
          above the forecast itself.
        </p>
      )}
    </>
  );
}

function CategoryTable({
  report,
  chosen,
  onChoose,
  format,
}: {
  report: DemandForecastReport;
  chosen: string;
  onChoose: (category: string) => void;
  format: ReturnType<typeof formatters>;
}) {
  const data = report.forecast!;
  const rows = [{ category: TOTAL, ...data.total }, ...data.categories];
  const total = (v: number) => (format.unit ? count(Math.round(v)) : rupees(v));
  return (
    <Panel
      title="Next 30 days by category"
      note="Click a row to see its chart. Each category has its own tested model."
    >
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 font-medium">Category</th>
              <th className="pb-2 pl-3 font-medium">Model used</th>
              <th className="pb-2 pl-3 text-right font-medium">Next 30 days</th>
              <th className="pb-2 pl-3 text-right font-medium">80% range</th>
              <th className="pb-2 pl-3 text-right font-medium">
                30-day total off by
              </th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {rows.map((row) => {
              const used = row.models.find((m) => m.key === row.chosen_model);
              const here = row.category === chosen;
              return (
                <tr
                  key={row.category || "total"}
                  className={`border-t border-line ${here ? "bg-accent-soft" : ""}`}
                >
                  <td className="py-1">
                    <button
                      type="button"
                      onClick={() => onChoose(row.category)}
                      aria-pressed={here}
                      className={`rounded-full px-2 py-1.5 text-left hover:underline ${row.category === TOTAL ? "font-semibold" : ""}`}
                    >
                      {row.category || "Whole business"}
                    </button>
                  </td>
                  <td className="py-1 pl-3">
                    {used?.name ?? "28-day average (untested)"}
                  </td>
                  <td className="py-1 pl-3 text-right">
                    {total(row.next_30_days.forecast)}
                  </td>
                  <td className="py-1 pl-3 text-right whitespace-nowrap">
                    {row.next_30_days.low === null ||
                    row.next_30_days.high === null
                      ? "–"
                      : `${total(row.next_30_days.low)} – ${total(row.next_30_days.high)}`}
                  </td>
                  <td className="py-1 pl-3 text-right">
                    {share(used?.total_error ?? null)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}
