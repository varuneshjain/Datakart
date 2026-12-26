"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useFilterQuery } from "@/components/sales/use-sales-report";

const TABS = [
  { href: "/dashboard/products", label: "Products" },
  { href: "/dashboard/products/pricing", label: "Pricing" },
];

/** Switches between the products list and pricing, keeping the period and marketplace. */
export function ProductTabs() {
  const path = usePathname();
  const query = useFilterQuery();
  return (
    <nav aria-label="Product pages" className="flex gap-2">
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
