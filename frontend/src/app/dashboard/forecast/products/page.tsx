import type { Metadata } from "next";
import { Suspense } from "react";

import { Dashboard } from "@/components/dashboard";

export const metadata: Metadata = { title: "Product forecast · DataKart" };

export default function Page() {
  return (
    <Suspense>
      <Dashboard view="forecast_products" />
    </Suspense>
  );
}
