"use client";

import { MarketplaceTable, MonthlyChart, RevenueToProfit, TopCategories } from "@/components/overview/charts";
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
          <div className="grid gap-4 lg:grid-cols-4">
            <MonthlyChart report={report} className="lg:col-span-3" />
            <TopCategories report={report} />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <RevenueToProfit report={report} />
            <MarketplaceTable report={report} />
          </div>
        </>
      )}
    </SalesFrame>
  );
}
