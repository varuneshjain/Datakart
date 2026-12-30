"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { MARKETPLACES, QUICK_PERIODS, type QuickPeriod } from "@/lib/analytics";
import { callApi, errorMessage, SignedOutError } from "@/lib/api";

const DEFAULT_PERIOD: QuickPeriod = "90d";

/** The period and marketplace live in the page address, so a view can be bookmarked or shared. */
export function useSalesFilters() {
  const params = useSearchParams();
  const router = useRouter();
  const path = usePathname();

  const asked = params.get("period");
  const period =
    QUICK_PERIODS.find((item) => item.id === asked)?.id ?? DEFAULT_PERIOD;
  const chosen = params.get("marketplace");
  const marketplace = MARKETPLACES.find((item) => item.id === chosen)?.id ?? "";

  const change = useCallback(
    (next: { period?: QuickPeriod; marketplace?: string }) => {
      const query = new URLSearchParams(params);
      const newPeriod = next.period ?? period;
      const newMarketplace = next.marketplace ?? marketplace;
      if (newPeriod === DEFAULT_PERIOD) query.delete("period");
      else query.set("period", newPeriod);
      if (newMarketplace) query.set("marketplace", newMarketplace);
      else query.delete("marketplace");
      const text = query.toString();
      router.replace(text ? `${path}?${text}` : path, { scroll: false });
    },
    [params, period, marketplace, path, router],
  );

  return { period, marketplace, change };
}

/** "?period=12m&marketplace=myntra" for links that keep the current filters, or "". */
export function useFilterQuery(): string {
  const params = useSearchParams();
  const query = new URLSearchParams();
  for (const key of ["period", "marketplace"]) {
    const value = params.get(key);
    if (value) query.set(key, value);
  }
  const text = query.toString();
  return text ? `?${text}` : "";
}

type Result<T> = { key: string } & ({ report: T } | { error: string });

/**
 * Loads one report from the API. While a new one loads, the last one stays
 * available, marked as loading, so the page does not jump.
 */
/** How long a report may take before the page gives up and offers to try again. */
export const REPORT_TIMEOUT_SECONDS = 60;

export function useReport<T>(path: string, onSignedOut: () => void) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<Result<T> | null>(null);
  const [shown, setShown] = useState<T | null>(null);
  const key = `${path}|${attempt}`;

  useEffect(() => {
    let active = true;
    // Up to a minute: the first visit after new data may train forecast and churn models
    // (about 25 seconds with 50,000 orders, see docs/LOAD_TEST.md). Later visits are quick.
    callApi(path, {}, REPORT_TIMEOUT_SECONDS)
      .then((response) => response.json() as Promise<T>)
      .then((report) => {
        if (!active) return;
        setResult({ key, report });
        setShown(report);
      })
      .catch((error) => {
        if (!active) return;
        if (error instanceof SignedOutError) onSignedOut();
        else setResult({ key, error: errorMessage(error) });
      });
    return () => {
      active = false;
    };
  }, [path, key, onSignedOut]);

  const loading = result?.key !== key;
  return {
    report: shown,
    loading,
    error: !loading && result && "error" in result ? result.error : null,
    retry: () => setAttempt((n) => n + 1),
  };
}
