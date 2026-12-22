import type { Metadata } from "next";

import { Dashboard } from "@/components/dashboard";

export const metadata: Metadata = { title: "Dashboard · MarketMind AI" };

export default function Page() {
  return <Dashboard />;
}
