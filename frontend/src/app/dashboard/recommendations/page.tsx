import type { Metadata } from "next";
import { Suspense } from "react";

import { Dashboard } from "@/components/dashboard";

export const metadata: Metadata = { title: "Recommendations · DataKart" };

export default function Page() {
  return (
    <Suspense>
      <Dashboard view="recommendations" />
    </Suspense>
  );
}
