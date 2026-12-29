"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ImportTabs } from "@/components/marketplaces/import-tabs";
import { Alert } from "@/components/ui";
import {
  callApi,
  errorMessage,
  SignedOutError,
  type Organization,
} from "@/lib/api";
import { count, dayLabel } from "@/lib/format";

type Gate = "self_serve" | "partner_gated" | "portal_or_email";

type Marketplace = {
  id: string;
  name: string;
  business_model: "marketplace" | "purchase_order" | null;
  live_connection: "not_connected";
  data_source: "csv_import" | "demo" | "none";
  demo_orders: number;
  imported_orders: number;
  last_order_day: string | null;
  last_import_at: string | null;
  access: {
    gate: Gate;
    summary: string;
    needs: string[];
    official_source: boolean;
    sources: { title: string; url: string }[];
  };
};

type Report = { checked: string; marketplaces: Marketplace[] };

const GATE: Record<Gate, { label: string; chip: string }> = {
  self_serve: {
    label: "A seller can set up API access",
    chip: "bg-teal text-white",
  },
  partner_gated: {
    label: "Needs the platform's approval",
    chip: "bg-amber text-amber-ink",
  },
  portal_or_email: {
    label: "Mostly portal and email",
    chip: "bg-amber text-amber-ink",
  },
};
const TILE = [
  "bg-rust",
  "bg-teal",
  "bg-indigo",
  "bg-navy",
  "bg-rust",
  "bg-teal",
];

function dataLine(m: Marketplace): string {
  if (m.data_source === "csv_import") {
    const last = m.last_import_at
      ? `, last import ${new Date(m.last_import_at).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric" })}`
      : "";
    return `${count(m.imported_orders)} orders from your CSV imports${last}`;
  }
  if (m.data_source === "demo")
    return `${count(m.demo_orders)} orders of synthetic demo data`;
  return "No orders yet";
}

export function Marketplaces({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    callApi(
      `/api/v1/marketplaces?${new URLSearchParams({ organization_id: organization.id })}`,
    )
      .then((response) => response.json() as Promise<Report>)
      .then((data) => {
        if (active) {
          setReport(data);
          setError(null);
        }
      })
      .catch((failure) => {
        if (!active) return;
        if (failure instanceof SignedOutError) onSignedOut();
        else setError(errorMessage(failure));
      });
    return () => {
      active = false;
    };
  }, [organization.id, onSignedOut, attempt]);

  return (
    <div className="space-y-6">
      <ImportTabs />
      <div>
        <p className="text-sm font-semibold tracking-wide text-muted uppercase">
          Marketplaces
        </p>
        <h1 className="mt-1 font-display text-3xl font-bold sm:text-4xl">
          Where your data comes from
        </h1>
      </div>
      <p className="rounded-2xl border border-line bg-white px-5 py-3 text-sm">
        <strong className="font-semibold">
          No marketplace is connected live.
        </strong>{" "}
        <span className="text-muted">
          DataKart does not pull data from any marketplace automatically yet.
          Your numbers come from the files you import, or from synthetic demo
          data. Below is what each marketplace offers for a live connection.
        </span>
      </p>

      {error && (
        <Alert>
          {error}{" "}
          <button
            type="button"
            onClick={() => setAttempt((n) => n + 1)}
            className="font-semibold underline"
          >
            Try again
          </button>
        </Alert>
      )}
      {!report && !error && (
        <p role="status" className="text-muted">
          Loading…
        </p>
      )}

      {report && (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            {report.marketplaces.map((m, index) => (
              <article
                key={m.id}
                className="pop flex flex-col overflow-hidden rounded-[28px] bg-white"
                style={{ animationDelay: `${index * 0.05}s` }}
              >
                <div
                  className={`flex flex-wrap items-center gap-3 p-6 text-white ${TILE[index % TILE.length]}`}
                >
                  <h2 className="font-display text-2xl font-bold">{m.name}</h2>
                  <span className="rounded-full bg-white/20 px-3 py-1 text-xs font-semibold">
                    Not connected
                  </span>
                  {m.business_model && (
                    <span className="ml-auto text-sm opacity-90">
                      {m.business_model === "purchase_order"
                        ? "Platform buys from you (purchase orders)"
                        : "You sell to customers"}
                    </span>
                  )}
                </div>
                <div className="flex flex-1 flex-col gap-4 p-6 text-sm">
                  <div>
                    <p className="text-xs text-muted">Data in DataKart</p>
                    <p className="font-semibold">{dataLine(m)}</p>
                    {m.last_order_day && (
                      <p className="text-muted">
                        Latest order {dayLabel(m.last_order_day)}
                      </p>
                    )}
                  </div>
                  <div className="rounded-2xl bg-canvas p-4">
                    <span
                      className={`rounded-full px-3 py-1 text-xs font-semibold ${GATE[m.access.gate].chip}`}
                    >
                      {GATE[m.access.gate].label}
                    </span>
                    <p className="mt-3">{m.access.summary}</p>
                    <p className="mt-3 text-xs text-muted">What it takes</p>
                    <ul className="mt-1 list-disc space-y-0.5 pl-5">
                      {m.access.needs.map((need) => (
                        <li key={need}>{need}</li>
                      ))}
                    </ul>
                  </div>
                  <p className="text-xs text-muted">
                    {m.access.official_source
                      ? "From the marketplace's own developer documentation: "
                      : "No official developer documentation was found; from integration partners' documentation: "}
                    {m.access.sources.map((s, i) => (
                      <span key={s.url}>
                        {i > 0 && ", "}
                        <a
                          href={s.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-indigo underline"
                        >
                          {s.title}
                        </a>
                      </span>
                    ))}
                    .
                  </p>
                  <Link
                    href="/dashboard/import"
                    className="mt-auto self-start rounded-full bg-navy px-5 py-2.5 font-semibold text-white hover:bg-navy/90"
                  >
                    Import a file
                  </Link>
                </div>
              </article>
            ))}
          </div>
          <p className="text-xs text-muted">
            Access details were checked on {dayLabel(report.checked)}.
            Marketplaces change their programmes and terms, so check again
            before building a connection.
          </p>
        </>
      )}
    </div>
  );
}
