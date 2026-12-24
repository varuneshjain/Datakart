"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useFilterQuery } from "@/components/sales/use-sales-report";

const TABS = [
  { href: "/dashboard/forecast", label: "Demand" },
  { href: "/dashboard/forecast/products", label: "Products" },
  { href: "/dashboard/forecast/stock", label: "Stock and reorder" },
];

/** Switches between the two forecast pages, keeping the marketplace choice. */
export function ForecastTabs() {
  const path = usePathname();
  const query = useFilterQuery();
  return (
    <nav aria-label="Forecast pages" className="flex gap-2">
      {TABS.map((tab) => (
        <Link
          key={tab.href}
          href={`${tab.href}${query}`}
          aria-current={path === tab.href ? "page" : undefined}
          className={`rounded-full px-4 py-2 text-sm ${
            path === tab.href
              ? "bg-indigo font-semibold text-white"
              : "border border-line bg-white hover:bg-accent-soft"
          }`}
        >
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}
