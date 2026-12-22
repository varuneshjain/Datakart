import type { Metadata } from "next";
import { Suspense } from "react";

import { Dashboard } from "@/components/dashboard";

export const metadata: Metadata = { title: "Overview · MarketMind AI" };

export default function Page() {
  return (
    <Suspense>
      <Dashboard view="overview" />
    </Suspense>
  );
}
