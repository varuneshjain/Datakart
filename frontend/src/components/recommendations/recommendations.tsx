"use client";

import Link from "next/link";
import { useState } from "react";

import { Panel } from "@/components/overview/charts";
import { ReportFrame } from "@/components/sales/sales-frame";
import {
  recommendationsPath,
  type Decision,
  type DecisionRow,
  type Recommendation,
  type RecommendationKind,
  type RecommendationMetric,
  type RecommendationsReport,
} from "@/lib/analytics";
import {
  callApi,
  errorMessage,
  SignedOutError,
  type Organization,
} from "@/lib/api";
import { count, rupees } from "@/lib/format";

const KINDS: Record<
  RecommendationKind,
  { label: string; chip: string; link: string | null }
> = {
  restock: {
    label: "Restock",
    chip: "bg-rust text-white",
    link: "/dashboard/forecast/stock",
  },
  poor_profitability: {
    label: "Loses money",
    chip: "bg-rust text-white",
    link: "/dashboard/products/pricing",
  },
  produce_more: {
    label: "Make more",
    chip: "bg-teal text-white",
    link: "/dashboard/forecast/products",
  },
  produce_less: {
    label: "Make less",
    chip: "bg-indigo text-white",
    link: "/dashboard/forecast/stock",
  },
  price_review: {
    label: "Price review",
    chip: "bg-amber text-amber-ink",
    link: "/dashboard/products/pricing",
  },
  category_demand: {
    label: "Category demand",
    chip: "bg-teal text-white",
    link: "/dashboard/forecast",
  },
  retention: {
    label: "Win back customers",
    chip: "bg-navy text-white",
    link: "/dashboard/customers/churn",
  },
};
const ORDER = Object.keys(KINDS) as RecommendationKind[];
// With every kind shown, each kind starts with its biggest few; its chip shows the rest.
const FIRST_OF_EACH_KIND = 3;
const CONFIDENCE = {
  High: "bg-teal/15 text-teal",
  Medium: "bg-amber/40 text-amber-ink",
  Low: "bg-canvas text-muted border border-line",
};
/** A timestamp from the database, shown in IST: "26 Dec 2026, 10:55". */
function istTime(iso: string, withTime = true): string {
  return new Date(iso).toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit", hour12: false } : {}),
  });
}

const DECISION_WORDS: Record<Decision, string> = {
  accepted: "Accepted",
  dismissed: "Dismissed",
  reopened: "Reopened",
};

function value(m: RecommendationMetric): string {
  if (m.value === null || m.value === "") return "–";
  if (typeof m.value === "string") return m.value;
  switch (m.unit) {
    case "rupees":
      return rupees(m.value);
    case "percent":
      return `${(m.value * 100).toFixed(0)}%`;
    case "days":
      return `${count(Math.round(m.value))} days`;
    case "units":
      return Number.isInteger(m.value) || m.value >= 10
        ? count(Math.round(m.value))
        : m.value.toFixed(2);
    default:
      return count(m.value);
  }
}

export function Recommendations({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  const [refresh, setRefresh] = useState(0);
  return (
    <ReportFrame<RecommendationsReport>
      title="Advice"
      exportAs="advice"
      organization={organization}
      onSignedOut={onSignedOut}
      path={(id: string) => recommendationsPath(id, refresh)}
      periods={false}
      marketplaces={false}
      loadingText="Checking stock, forecasts, prices and customers… the first time takes several seconds."
      heading={() => "What to look at next"}
      isEmpty={(report) => report.recommendations === null}
      emptyText={{
        title: "Nothing to advise yet",
        hint: "Advice needs products, orders and stock.",
      }}
      footnote="Advice comes from fixed rules applied to numbers on the other pages. Nothing here is carried out automatically: accepting only records your decision."
    >
      {(report) => (
        <Body
          report={report}
          organization={organization}
          onSignedOut={onSignedOut}
          onDecided={() => setRefresh((n) => n + 1)}
        />
      )}
    </ReportFrame>
  );
}

function Body({
  report,
  organization,
  onSignedOut,
  onDecided,
}: {
  report: RecommendationsReport;
  organization: Organization;
  onSignedOut: () => void;
  onDecided: () => void;
}) {
  const data = report.recommendations!;
  const [chosen, setKind] = useState<RecommendationKind | null>(null);
  // If the last open item of the chosen kind was decided, show everything again.
  const kind = chosen && data.counts[chosen] > 0 ? chosen : null;
  const shown =
    kind === null
      ? ORDER.flatMap((k) =>
          data.open.filter((r) => r.kind === k).slice(0, FIRST_OF_EACH_KIND),
        )
      : data.open.filter((r) => r.kind === kind);
  const hidden = ORDER.filter(
    (k) =>
      kind === null &&
      data.open.filter((r) => r.kind === k).length > FIRST_OF_EACH_KIND,
  );
  const total = ORDER.reduce((sum, k) => sum + data.counts[k], 0);

  async function decide(
    rec: Recommendation,
    decision: Decision,
    note: string,
  ): Promise<string | null> {
    try {
      await callApi("/api/v1/recommendations/decisions", {
        method: "POST",
        body: JSON.stringify({
          organization_id: organization.id,
          recommendation_key: rec.key,
          kind: rec.kind,
          title: rec.title,
          decision,
          note: note.trim() || null,
        }),
      });
      onDecided();
      return null;
    } catch (error) {
      if (error instanceof SignedOutError) onSignedOut();
      return errorMessage(error);
    }
  }

  return (
    <>
      <p className="rounded-2xl border border-line bg-white px-5 py-3 text-sm">
        <strong className="font-semibold">
          Nothing happens automatically.
        </strong>{" "}
        <span className="text-muted">
          Each piece of advice shows its reason and numbers. Accept or dismiss
          only records your decision; it then leaves this list for{" "}
          {data.snooze_days} days. Stock advice assumes a {data.lead_time_days}
          -day lead time.
        </span>
        {!data.can_decide && (
          <span className="mt-1 block text-muted">
            Viewers can read advice but cannot decide.
          </span>
        )}
      </p>

      <div
        role="group"
        aria-label="Kind of advice"
        className="flex flex-wrap gap-2"
      >
        <button
          type="button"
          aria-pressed={kind === null}
          onClick={() => setKind(null)}
          className={`rounded-full px-4 py-2 text-sm ${kind === null ? "bg-navy font-semibold text-white" : "border border-line bg-white hover:bg-accent-soft"}`}
        >
          All <span className="tabular-nums">{count(total)}</span>
        </button>
        {ORDER.filter((k) => data.counts[k] > 0).map((k) => (
          <button
            key={k}
            type="button"
            aria-pressed={kind === k}
            onClick={() => setKind(kind === k ? null : k)}
            className={`rounded-full px-4 py-2 text-sm ${kind === k ? "bg-navy font-semibold text-white" : "border border-line bg-white hover:bg-accent-soft"}`}
          >
            {KINDS[k].label}{" "}
            <span className="tabular-nums">{count(data.counts[k])}</span>
          </button>
        ))}
      </div>

      {shown.length === 0 ? (
        <p className="rounded-[28px] bg-white p-8 text-center text-muted">
          No open advice of this kind.
        </p>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {shown.map((rec, index) => (
            <Card
              key={rec.key}
              rec={rec}
              index={index}
              canDecide={data.can_decide}
              onDecide={decide}
            />
          ))}
        </div>
      )}
      {hidden.length > 0 && (
        <div className="-mt-2 flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted">
            Showing the biggest {FIRST_OF_EACH_KIND} of each kind.
          </span>
          {hidden.map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => setKind(k)}
              className="rounded-full border border-line bg-white px-4 py-2 hover:bg-accent-soft"
            >
              Show all {count(data.counts[k])} {KINDS[k].label}
            </button>
          ))}
        </div>
      )}
      {ORDER.filter((k) => kind === k && data.more[k]).map((k) => (
        <p key={k} className="-mt-2 text-sm text-muted">
          {count(data.more[k]!)} more &quot;{KINDS[k].label}&quot; items with
          smaller impact are not listed. The full list is on{" "}
          <Link
            href={KINDS[k].link ?? "/dashboard"}
            className="font-semibold text-indigo hover:underline"
          >
            its page
          </Link>
          .
        </p>
      ))}

      {data.held_back.length > 0 && (
        <Panel
          title="Held back"
          note="Advice that would work against other advice for the same product. It is shown so you can see why."
        >
          <ul className="space-y-3">
            {data.held_back.map((rec) => (
              <li
                key={rec.key}
                className="rounded-2xl bg-canvas px-4 py-3 text-sm"
              >
                <p className="font-semibold">{rec.title}</p>
                <p className="mt-1 text-muted">{rec.held_because}</p>
              </li>
            ))}
          </ul>
        </Panel>
      )}

      {data.decided.length > 0 && (
        <Panel
          title={`Decided in the last ${data.snooze_days} days`}
          note="Still found by the rules, but out of the open list until the time is up. Reopen to bring one back now."
        >
          <ul className="space-y-3">
            {data.decided.map((rec) => (
              <DecidedRow
                key={rec.key}
                rec={rec}
                canDecide={data.can_decide}
                onDecide={decide}
              />
            ))}
          </ul>
        </Panel>
      )}

      <History rows={data.history} />

      <Panel title="How advice is chosen">
        <ul className="grid list-disc gap-x-8 gap-y-1.5 pl-5 text-sm lg:grid-cols-2">
          <li>
            <strong>Restock:</strong> stock is out, or at or below its reorder
            point.
          </li>
          <li>
            <strong>Loses money:</strong> the average price is below break-even
            over the last 90 days.
          </li>
          <li>
            <strong>Make more:</strong> units in the last 8 weeks are at least
            25% above the 8 weeks before.
          </li>
          <li>
            <strong>Make less:</strong> overstocked, and stock is far too high
            or sales are falling.
          </li>
          <li>
            <strong>Price review:</strong> profitable, but less than 10% above
            break-even.
          </li>
          <li>
            <strong>Category demand:</strong> the last 30 days sold at least 20%
            more than the 30 before.
          </li>
          <li>
            <strong>Win back customers:</strong> high churn risk and among the
            top quarter by spend.
          </li>
          <li>
            <strong>Confidence</strong> comes from how well the forecast or
            model did when tested, or from how many units the numbers rest on.
          </li>
        </ul>
        <p className="mt-3 text-xs text-muted">
          At most {data.max_per_kind} items of each kind are listed, biggest
          impact first.
        </p>
      </Panel>
    </>
  );
}

function Card({
  rec,
  index,
  canDecide,
  onDecide,
}: {
  rec: Recommendation;
  index: number;
  canDecide: boolean;
  onDecide: (
    rec: Recommendation,
    decision: Decision,
    note: string,
  ) => Promise<string | null>;
}) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const kind = KINDS[rec.kind];

  async function choose(decision: Decision) {
    setBusy(true);
    setProblem(null);
    const failed = await onDecide(rec, decision, note);
    if (failed) {
      setProblem(failed);
      setBusy(false);
    }
  }

  return (
    <article
      className="pop flex flex-col gap-4 rounded-[28px] bg-white p-6"
      style={{ animationDelay: `${Math.min(index, 8) * 0.04}s` }}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`rounded-full px-3 py-1 text-xs font-semibold ${kind.chip}`}
        >
          {kind.label}
        </span>
        <span
          className={`rounded-full px-3 py-1 text-xs font-semibold ${CONFIDENCE[rec.confidence]}`}
        >
          {rec.confidence} confidence
        </span>
      </div>
      <div>
        <h3 className="font-display text-xl font-bold">{rec.title}</h3>
        <p className="mt-0.5 text-sm text-muted">{rec.subject_name}</p>
      </div>
      <p className="text-sm">{rec.reason}</p>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 rounded-2xl bg-canvas p-4 text-sm sm:grid-cols-3">
        {rec.metrics.map((m) => (
          <div key={m.label} className="min-w-0">
            <dt className="text-xs text-muted">{m.label}</dt>
            <dd className="font-semibold tabular-nums break-words">
              {value(m)}
            </dd>
          </div>
        ))}
      </dl>
      <p className="text-sm">
        <span className="font-semibold">Expected impact: </span>
        {rec.impact}
      </p>
      <p className="rounded-2xl border border-line px-4 py-3 text-sm">
        <span className="font-semibold">Suggested action: </span>
        {rec.action}
      </p>
      {rec.conflicts.map((c) => (
        <p
          key={c}
          className="rounded-2xl bg-rust/10 px-4 py-2.5 text-sm text-rust"
        >
          {c}
        </p>
      ))}
      <p className="text-xs text-muted">
        Why this confidence: {rec.confidence_why}
      </p>
      {rec.previous_decision && (
        <p className="text-xs text-muted">
          {DECISION_WORDS[rec.previous_decision.decision]} on{" "}
          {istTime(rec.previous_decision.decided_at, false)}
          {rec.previous_decision.note
            ? `: "${rec.previous_decision.note}"`
            : ""}
          . The rules still find it.
        </p>
      )}
      {canDecide && (
        <div className="mt-auto space-y-2 border-t border-line pt-4">
          <label className="block text-sm">
            <span className="sr-only">Note (optional)</span>
            <input
              type="text"
              value={note}
              maxLength={1000}
              onChange={(event) => setNote(event.target.value)}
              placeholder="Note (optional), for example: ordered on Monday"
              className="w-full rounded-full border border-line bg-canvas px-4 py-2.5 outline-none focus:border-accent focus:bg-white"
            />
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => choose("accepted")}
              className="rounded-full bg-navy px-5 py-2.5 text-sm font-semibold text-white hover:bg-navy/90 disabled:opacity-50"
            >
              Accept
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => choose("dismissed")}
              className="rounded-full border border-line px-5 py-2.5 text-sm hover:bg-accent-soft disabled:opacity-50"
            >
              Dismiss
            </button>
            {kind.link && (
              <Link
                href={kind.link}
                className="ml-auto text-sm font-semibold text-indigo underline-offset-4 hover:underline"
              >
                See the numbers
              </Link>
            )}
          </div>
          {problem && (
            <p role="alert" className="text-sm text-rust">
              {problem}
            </p>
          )}
        </div>
      )}
    </article>
  );
}

function DecidedRow({
  rec,
  canDecide,
  onDecide,
}: {
  rec: Recommendation;
  canDecide: boolean;
  onDecide: (
    rec: Recommendation,
    decision: Decision,
    note: string,
  ) => Promise<string | null>;
}) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const last = rec.previous_decision!;
  return (
    <li className="flex flex-wrap items-center gap-3 rounded-2xl bg-canvas px-4 py-3 text-sm">
      <span
        className={`rounded-full px-3 py-1 text-xs font-semibold ${KINDS[rec.kind].chip}`}
      >
        {KINDS[rec.kind].label}
      </span>
      <span className="min-w-0 flex-1">
        <span className="font-semibold">{rec.title}</span>
        <span className="block text-xs text-muted">
          {DECISION_WORDS[last.decision]} on {istTime(last.decided_at, false)}
          {last.note ? `: "${last.note}"` : ""}
        </span>
      </span>
      {canDecide && (
        <button
          type="button"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            const failed = await onDecide(rec, "reopened", "");
            if (failed) {
              setProblem(failed);
              setBusy(false);
            }
          }}
          className="rounded-full border border-line bg-white px-4 py-2 text-sm hover:bg-accent-soft disabled:opacity-50"
        >
          Reopen
        </button>
      )}
      {problem && (
        <p role="alert" className="w-full text-sm text-rust">
          {problem}
        </p>
      )}
    </li>
  );
}

function History({ rows }: { rows: DecisionRow[] }) {
  return (
    <Panel
      title="History of decisions"
      note="Every decision is kept, newest first. Decisions are never changed or deleted."
    >
      {rows.length === 0 ? (
        <p className="text-sm text-muted">No decisions yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="text-xs text-muted">
              <tr>
                <th className="pb-2 font-medium">When</th>
                <th className="pb-2 pl-3 font-medium">Who</th>
                <th className="pb-2 pl-3 font-medium">Decision</th>
                <th className="pb-2 pl-3 font-medium">Advice</th>
                <th className="pb-2 pl-3 font-medium">Note</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr
                  key={`${r.recommendation_key}-${r.decided_at}`}
                  className="border-t border-line align-top"
                >
                  <td className="py-2 whitespace-nowrap tabular-nums">
                    {istTime(r.decided_at)}
                  </td>
                  <td className="py-2 pl-3">{r.decided_by}</td>
                  <td className="py-2 pl-3">{DECISION_WORDS[r.decision]}</td>
                  <td className="py-2 pl-3">{r.title}</td>
                  <td className="py-2 pl-3 text-muted">{r.note ?? "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}
