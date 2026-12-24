"use client";

import {
  Area,
  Bar,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { ForecastModelScores } from "@/lib/analytics";

const ACTUAL = "#1f3b73"; // indigo
const FORECAST = "#a3401b"; // rust
const BAND = "#f08a4b"; // rust-soft
const STOCKOUT = "#f4c653"; // amber
const GRID = "#e6ebf2";
const AXIS_TEXT = "#52617a";

export type ChartPoint = {
  x: string;
  actual: number | null;
  forecast: number | null;
  range: [number, number] | null;
  stockout?: boolean;
};

type TipProps = {
  active?: boolean;
  payload?: { payload: ChartPoint }[];
  label: (x: string) => string;
  value: (v: number) => string;
};

function Tip({ active, payload, label, value }: TipProps) {
  const point = payload?.[0]?.payload;
  if (!active || !point) return null;
  return (
    <div className="rounded-lg border border-line bg-white px-3 py-2 text-sm shadow-sm">
      <p className="font-medium">{label(point.x)}</p>
      {point.actual !== null && (
        <p className="tabular-nums">
          Actual {value(point.actual)}
          {point.stockout && (
            <span className="text-muted"> · stockout week</span>
          )}
        </p>
      )}
      {point.forecast !== null && point.actual === null && (
        <>
          <p className="tabular-nums">Forecast {value(point.forecast)}</p>
          {point.range && (
            <p className="text-muted tabular-nums">
              80% range {value(point.range[0])} – {value(point.range[1])}
            </p>
          )}
        </>
      )}
    </div>
  );
}

/**
 * Actual demand (line or bars) followed by the forecast (dashed) and its 80% range (shaded).
 * The last actual point also carries the forecast value, so the two lines meet.
 */
export function ForecastChart({
  points,
  bars = false,
  label,
  tick,
  value,
  axis,
}: {
  points: ChartPoint[];
  /** Weekly product data reads better as bars. */
  bars?: boolean;
  /** Tooltip heading for an x value. */
  label: (x: string) => string;
  /** Short axis label for an x value. */
  tick: (x: string) => string;
  /** Formats a demand value (units or rupees). */
  value: (v: number) => string;
  /** Short form for the y axis. */
  axis: (v: number) => string;
}) {
  const lastActual = [...points].reverse().find((p) => p.actual !== null)?.x;
  return (
    <div>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={points}
            margin={{ top: 8, right: 8, bottom: 0, left: 8 }}
          >
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis
              dataKey="x"
              tickFormatter={tick}
              tick={{ fill: AXIS_TEXT, fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: GRID }}
              interval="preserveStartEnd"
              minTickGap={24}
            />
            <YAxis
              tickFormatter={axis}
              tick={{ fill: AXIS_TEXT, fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              width={64}
            />
            <Tooltip
              content={<Tip label={label} value={value} />}
              cursor={
                bars
                  ? { fill: "#eef3f9" }
                  : { stroke: AXIS_TEXT, strokeDasharray: "3 3" }
              }
            />
            <Area
              dataKey="range"
              name="80% range"
              stroke="none"
              fill={BAND}
              fillOpacity={0.28}
              isAnimationActive={false}
              connectNulls={false}
            />
            {bars ? (
              <Bar
                dataKey="actual"
                name="Actual"
                radius={[6, 6, 2, 2]}
                maxBarSize={22}
                isAnimationActive={false}
              >
                {points.map((p) => (
                  <Cell key={p.x} fill={p.stockout ? STOCKOUT : ACTUAL} />
                ))}
              </Bar>
            ) : (
              <Line
                dataKey="actual"
                name="Actual"
                stroke={ACTUAL}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4 }}
                isAnimationActive={false}
              />
            )}
            <Line
              dataKey="forecast"
              name="Forecast"
              stroke={FORECAST}
              strokeWidth={2}
              strokeDasharray="6 4"
              dot={
                bars
                  ? { r: 3, fill: FORECAST, stroke: "#fff", strokeWidth: 2 }
                  : false
              }
              activeDot={{ r: 4 }}
              isAnimationActive={false}
            />
            {lastActual && (
              <ReferenceLine
                x={lastActual}
                stroke={AXIS_TEXT}
                strokeDasharray="2 4"
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        <span>
          <span
            className="mr-1.5 inline-block h-0.5 w-4 align-middle"
            style={{ background: ACTUAL }}
          />
          Actual
        </span>
        <span>
          <span
            className="mr-1.5 inline-block h-0.5 w-4 align-middle"
            style={{
              backgroundImage: `linear-gradient(90deg, ${FORECAST} 60%, transparent 60%)`,
              backgroundSize: "6px 2px",
            }}
          />
          Forecast
        </span>
        <span>
          <span
            className="mr-1.5 inline-block size-3 rounded-sm align-middle"
            style={{ background: BAND, opacity: 0.4 }}
          />
          80% range
        </span>
        {bars && (
          <span>
            <span
              className="mr-1.5 inline-block size-3 rounded-sm align-middle"
              style={{ background: STOCKOUT }}
            />
            Stockout week (not used as demand)
          </span>
        )}
      </p>
    </div>
  );
}

function share(value: number | null): string {
  return value === null ? "–" : `${(value * 100).toFixed(1)}%`;
}

/** Every model's backtest results, the one in use marked. */
export function ModelTable({
  models,
  chosen,
  wapeLabel,
  totalLabel,
}: {
  models: ForecastModelScores[];
  chosen: string;
  wapeLabel: string;
  totalLabel: string;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[620px] text-sm">
        <thead className="text-xs text-muted">
          <tr>
            <th className="pb-2 text-left font-medium">Model</th>
            <th className="pb-2 pl-2 text-right font-medium">{wapeLabel}</th>
            <th className="pb-2 pl-2 text-right font-medium">MASE</th>
            <th className="pb-2 pl-2 text-right font-medium">{totalLabel}</th>
            <th className="pb-2 pl-2 text-right font-medium">80% range held</th>
          </tr>
        </thead>
        <tbody className="tabular-nums">
          {models.map((m) => {
            const used = m.key === chosen;
            return (
              <tr
                key={m.key}
                className={`border-t border-line ${used ? "font-semibold" : ""}`}
              >
                <td className="py-2">
                  {m.name}
                  <span className="ml-2 text-xs font-normal text-muted">
                    {m.kind}
                  </span>
                  {used && (
                    <span className="ml-2 rounded-full bg-indigo px-2 py-0.5 text-xs text-white">
                      used
                    </span>
                  )}
                </td>
                <td className="py-2 pl-2 text-right">{share(m.wape)}</td>
                <td className="py-2 pl-2 text-right">
                  {m.mase === null ? "–" : m.mase.toFixed(2)}
                </td>
                <td className="py-2 pl-2 text-right">{share(m.total_error)}</td>
                <td className="py-2 pl-2 text-right">{share(m.coverage)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export { share };
