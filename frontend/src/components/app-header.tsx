"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback } from "react";

import { PageHeader } from "@/components/ui";
import { createClient } from "@/lib/supabase/client";

const LINKS = [
  { href: "/dashboard", label: "Overview", keepsFilters: true },
  { href: "/dashboard/sales", label: "Sales", keepsFilters: true },
  { href: "/dashboard/products", label: "Products", keepsFilters: true },
  { href: "/dashboard/categories", label: "Categories", keepsFilters: true },
  { href: "/dashboard/customers", label: "Customers", keepsFilters: true },
  { href: "/dashboard/forecast", label: "Forecast", keepsFilters: true },
  { href: "/dashboard/recommendations", label: "Advice", keepsFilters: false },
  { href: "/dashboard/import", label: "Import data", keepsFilters: false },
];

/** Overview and Sales share the period and marketplace filters in the address. */
function NavLinks({ query = "" }: { query?: string }) {
  const path = usePathname();
  return (
    <>
      {LINKS.map((link) => {
        // A product's own page belongs under Products, Churn risk under Customers, product forecasts under Forecast.
        const nested = [
          "/dashboard/products",
          "/dashboard/customers",
          "/dashboard/forecast",
          "/dashboard/import",
        ].includes(link.href);
        const here =
          path === link.href || (nested && path.startsWith(`${link.href}/`));
        return (
          <Link
            key={link.href}
            href={
              link.keepsFilters && query ? `${link.href}?${query}` : link.href
            }
            aria-current={path === link.href ? "page" : undefined}
            className={`rounded-full px-3.5 py-2.5 text-sm sm:px-4 ${
              here
                ? "bg-navy font-semibold text-white"
                : "bg-white hover:bg-accent-soft"
            }`}
          >
            {link.label}
          </Link>
        );
      })}
    </>
  );
}

function NavLinksWithFilters() {
  const params = useSearchParams();
  const query = new URLSearchParams();
  for (const key of ["period", "marketplace"]) {
    const value = params.get(key);
    if (value) query.set(key, value);
  }
  return <NavLinks query={query.toString()} />;
}

export function useSignOut() {
  const router = useRouter();
  return useCallback(async () => {
    await createClient().auth.signOut();
    router.replace("/sign-in");
    router.refresh();
  }, [router]);
}

export function AppHeader() {
  const signOut = useSignOut();
  return (
    <PageHeader>
      <nav aria-label="App" className="flex flex-wrap items-center gap-1.5">
        <Suspense fallback={<NavLinks />}>
          <NavLinksWithFilters />
        </Suspense>
      </nav>
      <button
        type="button"
        onClick={signOut}
        className="rounded-full border border-line bg-white px-4 py-2.5 text-sm hover:bg-accent-soft"
      >
        Sign out
      </button>
    </PageHeader>
  );
}
