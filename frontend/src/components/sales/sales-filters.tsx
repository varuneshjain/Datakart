"use client";

import { MARKETPLACES, QUICK_PERIODS, type QuickPeriod } from "@/lib/analytics";

export function SalesFilters({
  period,
  marketplace,
  onChange,
}: {
  period: QuickPeriod;
  marketplace: string;
  onChange: (next: { period?: QuickPeriod; marketplace?: string }) => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <div role="group" aria-label="Period" className="flex rounded-lg border border-line bg-white p-1">
        {QUICK_PERIODS.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={period === item.id}
            onClick={() => onChange({ period: item.id })}
            className={`rounded-md px-3 py-1.5 text-sm ${
              period === item.id ? "bg-navy font-medium text-white" : "text-muted hover:bg-accent-soft"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>
      <label className="text-sm">
        <span className="sr-only">Marketplace</span>
        <select
          value={marketplace}
          onChange={(event) => onChange({ marketplace: event.target.value })}
          className="rounded-lg border border-line bg-white px-3 py-2 text-sm"
        >
          <option value="">All marketplaces</option>
          {MARKETPLACES.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
