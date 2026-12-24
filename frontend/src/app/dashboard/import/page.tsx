import type { Metadata } from "next";

import { ImportData } from "@/components/import-data";

export const metadata: Metadata = { title: "Import data · DataKart" };

export default function Page() {
  return <ImportData />;
}
