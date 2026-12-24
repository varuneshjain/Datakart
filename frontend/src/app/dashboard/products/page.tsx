import type { Metadata } from "next";
import { Suspense } from "react";

import { Dashboard } from "@/components/dashboard";

export const metadata: Metadata = { title: "Products · DataKart" };

export default function Page() {
  return (
    <Suspense>
      <Dashboard view="products" />
    </Suspense>
  );
}
