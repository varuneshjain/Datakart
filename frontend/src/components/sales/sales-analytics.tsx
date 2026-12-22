"use client";

import { CategoryTable, MarketplaceTable, MonthTable, TopProducts } from "@/components/overview/charts";
import { SalesFrame } from "@/components/sales/sales-frame";
import type { Organization } from "@/lib/api";

export function SalesAnalytics({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  return (
    <SalesFrame title="Sales analytics" organization={organization} onSignedOut={onSignedOut}>
      {(report) => (
        <>
          <MonthTable rows={report.by_month} />
          <div className="grid gap-6 lg:grid-cols-2">
            <MarketplaceTable report={report} />
            <CategoryTable report={report} />
          </div>
          <TopProducts rows={report.top_products} />
        </>
      )}
    </SalesFrame>
  );
}
