import type { Metadata } from "next";
import { Suspense } from "react";

import { Dashboard } from "@/components/dashboard";

export const metadata: Metadata = { title: "Stock and reorder · DataKart" };

export default function Page() {
  return (
    <Suspense>
      <Dashboard view="stock" />
    </Suspense>
  );
}
