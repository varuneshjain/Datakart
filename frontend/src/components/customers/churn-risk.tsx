"use client";

import { useMemo, useState } from "react";

import { CustomerTabs } from "@/components/customers/customer-tabs";
import { Panel } from "@/components/overview/charts";
import { ReportFrame } from "@/components/sales/sales-frame";
import { MARKETPLACES, churnPath, type ChurnReport, type RiskLevel } from "@/lib/analytics";
import type { Organization } from "@/lib/api";
import { count, dayLabel, rupees, shortRupees } from "@/lib/format";

const LEVELS: { level: RiskLevel; tile: string; pill: string }[] = [
  { level: "High", tile: "bg-rust text-white", pill: "bg-rust text-white" },
  { level: "Medium", tile: "bg-amber text-amber-ink", pill: "bg-amber text-amber-ink" },
  { level: "Low", tile: "bg-teal text-white", pill: "bg-teal text-white" },
];
const PILL = Object.fromEntries(LEVELS.map((l) => [l.level, l.pill])) as Record<RiskLevel, string>;
const MODEL_NAMES = {
  simple_rule: "Simple rule (days since last order)",
  logistic_regression: "Logistic regression",
  random_forest: "Random forest",
};
const MARKETPLACE_NAMES = Object.fromEntries(MARKETPLACES.map((m) => [m.id, m.name]));
const PAGE = 50;

export function ChurnRisk({ organization, onSignedOut }: { organization: Organization; onSignedOut: () => void }) {
  return (
    <div className="space-y-4">
      <CustomerTabs />
      <ReportFrame<ChurnReport>
        title="Customers · churn risk"
        organization={organization}
        onSignedOut={onSignedOut}
        path={(id: string, _period, marketplace: string) => churnPath(id, marketplace)}
        periods={false}
        heading={(report) => (
          <>
            Who may stop buying{" "}
            <span className="block text-base font-medium text-muted sm:inline">
              in the 90 days after {report.data_range ? dayLabel(report.data_range.last_day) : "the last day"}
            </span>
          </>
        )}
        isEmpty={(report) => report.model === null || report.customers.length === 0}
        emptyText={{
          title: "No churn risk to show",
          hint: "It needs customer orders over at least 9 months (6 months of history and 90 days to check). Blinkit and Zepto purchase orders have no customer.",
        }}
        footnote="Churn: no order in the next 90 days. Customers with no order for over a year are left out. Customers are shown by their marketplace ID only."
      >
        {(report) => <Body report={report} />}
      </ReportFrame>
    </div>
  );
}

function Body({ report }: { report: ChurnReport }) {
  const model = report.model!;
  const [chosen, setChosen] = useState<RiskLevel | null>(null);
  return (
    <>
      {!model.shown && (
        <p className="rounded-2xl border border-amber bg-amber/30 px-5 py-3 text-sm text-amber-ink">
          <strong className="font-semibold">Simple rule, not the model.</strong> {model.why} Risk below comes only from
          days since the last order: high after 120 days, medium after 60.
        </p>
      )}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {LEVELS.map(({ level, tile }, index) => {
          const numbers = report.levels[level] ?? { customers: 0, spend_365: 0 };
          const pressed = chosen === level;
          return (
            <button
              key={level}
              type="button"
              aria-pressed={pressed}
              onClick={() => setChosen(pressed ? null : level)}
              className={`pop tile flex min-h-44 flex-col justify-between gap-3 rounded-[28px] p-6 text-left ${tile} ${
                pressed ? "ring-4 ring-navy ring-offset-2 ring-offset-canvas" : ""
              }`}
              style={{ animationDelay: `${index * 0.06}s` }}
            >
              <span className="text-[15px] font-medium opacity-90">{level} risk</span>
              <span>
                <span className="block font-display text-4xl font-bold tabular-nums">{count(numbers.customers)}</span>
                <span className="block text-sm opacity-90">
                  customers who spent {shortRupees(numbers.spend_365)} in a year
                </span>
              </span>
            </button>
          );
        })}
        <section className="pop flex min-h-44 flex-col justify-between gap-3 rounded-[28px] bg-navy p-6 text-white">
          <h2 className="text-[15px] font-medium text-white/80">How sure is this?</h2>
          {model.shown ? (
            <div>
              <p className="font-display text-2xl font-bold">{MODEL_NAMES[model.chosen_model]}</p>
              <p className="mt-1 text-sm text-white/80">
                Tested on {count(model.test_counts.churned + model.test_counts.stayed)} customers of{" "}
                {dayLabel(model.plan.test)}: PR-AUC {model.metrics[model.chosen_model].pr_auc.toFixed(2)} against{" "}
                {model.metrics.simple_rule.pr_auc.toFixed(2)} for the simple rule.
              </p>
            </div>
          ) : (
            <p className="text-sm text-white/80">The model is not shown. See the evaluation below.</p>
          )}
        </section>
      </div>
      <p className="-mt-2 text-xs text-muted">
        Click a risk level to show only its customers. {count(report.lost_customers)} customers have not ordered for
        over a year and are left out.
      </p>

      <CustomerTable report={report} chosen={chosen} onClear={() => setChosen(null)} />
      <Evaluation report={report} />
    </>
  );
}

function CustomerTable({
  report,
  chosen,
  onClear,
}: {
  report: ChurnReport;
  chosen: RiskLevel | null;
  onClear: () => void;
}) {
  const [search, setSearch] = useState("");
  const [shown, setShown] = useState(PAGE);
  const showModel = report.model!.shown;
  const rows = useMemo(() => {
    const words = search.trim().toLowerCase();
    return report.customers.filter(
      (c) =>
        (!chosen || c.level === chosen) &&
        (!words || [c.customer, c.city ?? ""].some((v) => v.toLowerCase().includes(words))),
    );
  }, [report.customers, chosen, search]);

  return (
    <Panel
      title={chosen ? `${chosen} risk customers` : "Customers by risk"}
      note="Highest risk first; within each level, the customers who spent most first."
    >
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <label className="text-sm">
          <span className="sr-only">Search customers</span>
          <input
            type="search"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setShown(PAGE);
            }}
            placeholder="Search by customer ID or city"
            className="w-72 max-w-full rounded-full border border-line bg-canvas px-4 py-2.5 outline-none focus:border-accent focus:bg-white"
          />
        </label>
        {chosen && (
          <button type="button" onClick={onClear} className="rounded-full border border-line px-4 py-2.5 text-sm hover:bg-accent-soft">
            Show all levels
          </button>
        )}
        <span className="text-sm text-muted">{count(rows.length)} customers</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[860px] text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 font-medium">Customer</th>
              <th className="pb-2 pl-3 font-medium">Risk</th>
              <th className="pb-2 pl-3 font-medium">{showModel ? "Why" : "Based on"}</th>
              <th className="pb-2 pl-3 text-right font-medium">Days since order</th>
              <th className="pb-2 pl-3 text-right font-medium">Orders (year)</th>
              <th className="pb-2 pl-3 text-right font-medium">Spent (year)</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {rows.slice(0, shown).map((c) => (
              <tr key={c.customer} className="border-t border-line align-top">
                <td className="py-2.5 pr-3">
                  <p className="font-medium">{c.customer}</p>
                  <p className="text-xs text-muted">
                    {MARKETPLACE_NAMES[c.marketplace_id] ?? c.marketplace_id}
                    {c.city ? ` · ${c.city}` : ""}
                  </p>
                </td>
                <td className="py-2.5 pl-3 whitespace-nowrap">
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${PILL[c.level]}`}>{c.level}</span>
                  {c.probability !== null && (
                    <span className="ml-2 text-xs text-muted">{Math.round(c.probability * 100)}%</span>
                  )}
                </td>
                <td className="py-2.5 pl-3">
                  {c.reasons.length === 0 ? (
                    <span className="text-muted">{c.level === "Low" ? "–" : "No single reason stands out"}</span>
                  ) : (
                    <ul className="space-y-0.5">
                      {c.reasons.map((reason) => (
                        <li key={reason}>{reason}</li>
                      ))}
                    </ul>
                  )}
                </td>
                <td className="py-2.5 pl-3 text-right">{count(c.recency_days)}</td>
                <td className="py-2.5 pl-3 text-right">{count(c.orders_365)}</td>
                <td className="py-2.5 pl-3 text-right">{rupees(c.spend_365)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && <p className="py-4 text-sm text-muted">No customers match.</p>}
      {rows.length > shown && (
        <button
          type="button"
          onClick={() => setShown((n) => n + PAGE)}
          className="mt-4 rounded-full border border-line bg-white px-5 py-2.5 text-sm font-semibold hover:bg-accent-soft"
        >
          Show {Math.min(PAGE, rows.length - shown)} more
        </button>
      )}
      <p className="mt-3 text-xs text-muted">
        Spent: value of orders placed, GST included, before returns. Reasons: what raises this customer&apos;s risk the
        most compared with a typical customer.
      </p>
    </Panel>
  );
}

function Evaluation({ report }: { report: ChurnReport }) {
  const model = report.model!;
  const total = model.test_counts.churned + model.test_counts.stayed;
  return (
    <Panel
      title="How the model was tested"
      note={`Trained on ${model.plan.train.length} monthly snapshots (${dayLabel(model.plan.train[0])} to ${dayLabel(
        model.plan.train.at(-1)!,
      )}), tested on ${dayLabel(model.plan.test)}: ${count(model.test_counts.churned)} churned, ${count(
        model.test_counts.stayed,
      )} stayed. No training outcome reaches the test day.`}
    >
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[440px] text-sm">
            <thead className="text-xs text-muted">
              <tr>
                <th className="pb-2 text-left font-medium">Model</th>
                <th className="pb-2 pl-2 text-right font-medium">PR-AUC</th>
                <th className="pb-2 pl-2 text-right font-medium">ROC-AUC</th>
                <th className="pb-2 pl-2 text-right font-medium">Brier</th>
                <th className="pb-2 pl-2 text-right font-medium">Top 10% lift</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {(Object.keys(MODEL_NAMES) as (keyof typeof MODEL_NAMES)[]).map((name) => {
                const m = model.metrics[name];
                const kept = name === model.chosen_model;
                return (
                  <tr key={name} className={`border-t border-line ${kept ? "font-semibold" : ""}`}>
                    <td className="py-2">
                      {MODEL_NAMES[name]}
                      {kept && <span className="ml-2 rounded-full bg-indigo px-2 py-0.5 text-xs text-white">kept</span>}
                    </td>
                    <td className="py-2 pl-2 text-right">{m.pr_auc.toFixed(3)}</td>
                    <td className="py-2 pl-2 text-right">{m.roc_auc.toFixed(3)}</td>
                    <td className="py-2 pl-2 text-right">{m.brier.toFixed(3)}</td>
                    <td className="py-2 pl-2 text-right">{m.top_decile_lift.toFixed(2)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-muted">
            Higher is better, except Brier (lower is better). Logistic regression is kept unless random forest is clearly
            better, because its reasons are easier to trust. With {Math.round((model.test_counts.churned / total) * 100)}%
            of test customers churning, the highest possible lift is {(total / model.test_counts.churned).toFixed(2)}.
          </p>
        </div>
        <div>
          <h3 className="text-sm font-semibold">Predicted risk against what happened</h3>
          <p className="text-xs text-muted">Test customers in ten equal groups, lowest predicted risk first.</p>
          <ul className="mt-3 space-y-1.5">
            {model.calibration.map((row, index) => (
              <li key={index} className="grid grid-cols-[1.5rem_1fr_5.5rem] items-center gap-2 text-xs tabular-nums">
                <span className="text-muted">{index + 1}</span>
                <span className="relative h-3 rounded-full bg-canvas" aria-hidden="true">
                  <span className="absolute inset-y-0 left-0 rounded-full bg-indigo/40" style={{ width: `${row.predicted * 100}%` }} />
                  <span className="absolute inset-y-0.5 left-0 rounded-full bg-rust" style={{ width: `${row.actual * 100}%` }} />
                </span>
                <span className="text-right">
                  {Math.round(row.predicted * 100)}% / {Math.round(row.actual * 100)}%
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-muted">
            <span className="mr-1 inline-block size-2.5 rounded-full bg-indigo/40 align-middle" /> predicted
            <span className="mr-1 ml-3 inline-block size-2.5 rounded-full bg-rust align-middle" /> actually churned
          </p>
        </div>
      </div>
    </Panel>
  );
}
