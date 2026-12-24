"use client";

import { MARKETPLACES, QUICK_PERIODS, type QuickPeriod } from "@/lib/analytics";

export function SalesFilters({
  period,
  marketplace,
  onChange,
  periods = true,
  marketplaces = true,
}: {
  period: QuickPeriod;
  marketplace: string;
  onChange: (next: { period?: QuickPeriod; marketplace?: string }) => void;
  periods?: boolean;
  /** false hides the marketplace choice, for pages where it does not apply. */
  marketplaces?: boolean;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div
        role="group"
        aria-label="Period"
        className={periods ? "flex flex-wrap gap-2" : "hidden"}
      >
        {QUICK_PERIODS.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={period === item.id}
            onClick={() => onChange({ period: item.id })}
            className={`rounded-full border px-4 py-2.5 text-sm ${
              period === item.id
                ? "border-navy bg-navy font-semibold text-white"
                : "border-line bg-white hover:bg-accent-soft"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>
      <label className={marketplaces ? "text-sm" : "hidden"}>
        <span className="sr-only">Marketplace</span>
        <select
          value={marketplace}
          onChange={(event) => onChange({ marketplace: event.target.value })}
          className="rounded-full border border-line bg-white px-4 py-2.5 text-sm"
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
