"use client";

import { MonthlyChart, RevenueToProfit } from "@/components/overview/charts";
import { Kpis } from "@/components/overview/kpis";
import { SalesFrame } from "@/components/sales/sales-frame";
import type { Organization } from "@/lib/api";

export function SalesOverview({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  return (
    <SalesFrame title="Overview" organization={organization} onSignedOut={onSignedOut}>
      {(report) => (
        <>
          <Kpis report={report} />
          <div className="grid gap-6 lg:grid-cols-5">
            <div className="min-w-0 lg:col-span-3">
              <MonthlyChart report={report} />
            </div>
            <div className="min-w-0 lg:col-span-2">
              <RevenueToProfit report={report} />
            </div>
          </div>
        </>
      )}
    </SalesFrame>
  );
}
