"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { MARKETPLACES, QUICK_PERIODS, loadSales, type QuickPeriod, type SalesReport } from "@/lib/analytics";
import { errorMessage, SignedOutError } from "@/lib/api";

const DEFAULT_PERIOD: QuickPeriod = "90d";

/** The period and marketplace live in the page address, so a view can be bookmarked or shared. */
export function useSalesFilters() {
  const params = useSearchParams();
  const router = useRouter();
  const path = usePathname();

  const asked = params.get("period");
  const period = QUICK_PERIODS.find((item) => item.id === asked)?.id ?? DEFAULT_PERIOD;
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

type Result = { key: string } & ({ report: SalesReport } | { error: string });

/** Loads the report. While a new one loads, the last one stays available, marked as loading. */
export function useSalesReport(
  organizationId: string,
  period: QuickPeriod,
  marketplace: string,
  onSignedOut: () => void,
) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [shown, setShown] = useState<SalesReport | null>(null);
  const key = `${organizationId}|${period}|${marketplace}|${attempt}`;

  useEffect(() => {
    let active = true;
    loadSales(organizationId, period, marketplace)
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
  }, [organizationId, period, marketplace, key, onSignedOut]);

  const loading = result?.key !== key;
  return {
    report: shown,
    loading,
    error: !loading && result && "error" in result ? result.error : null,
    retry: () => setAttempt((n) => n + 1),
  };
}
