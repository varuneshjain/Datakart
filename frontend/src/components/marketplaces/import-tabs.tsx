"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/dashboard/import", label: "Import data" },
  { href: "/dashboard/import/marketplaces", label: "Marketplaces" },
];

/** Switches between importing files and the marketplaces' connection status. */
export function ImportTabs() {
  const path = usePathname();
  return (
    <nav aria-label="Data pages" className="flex gap-2">
      {TABS.map((tab) => (
        <Link
          key={tab.href}
          href={tab.href}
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
