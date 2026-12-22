"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback } from "react";

import { PageHeader } from "@/components/ui";
import { createClient } from "@/lib/supabase/client";

const LINKS = [
  { href: "/dashboard", label: "Overview", keepsFilters: true },
  { href: "/dashboard/sales", label: "Sales", keepsFilters: true },
  { href: "/dashboard/import", label: "Import data", keepsFilters: false },
];

/** Overview and Sales share the period and marketplace filters in the address. */
function NavLinks({ query = "" }: { query?: string }) {
  const path = usePathname();
  return (
    <>
      {LINKS.map((link) => (
        <Link
          key={link.href}
          href={link.keepsFilters && query ? `${link.href}?${query}` : link.href}
          aria-current={path === link.href ? "page" : undefined}
          className={`rounded-md px-2.5 py-1.5 text-sm sm:px-3 ${
            path === link.href ? "bg-white/15 font-medium" : "hover:bg-white/10"
          }`}
        >
          {link.label}
        </Link>
      ))}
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
      <nav aria-label="App" className="flex items-center gap-1">
        <Suspense fallback={<NavLinks />}>
          <NavLinksWithFilters />
        </Suspense>
      </nav>
      <button
        type="button"
        onClick={signOut}
        className="rounded-md border border-white/30 px-3 py-1.5 text-sm hover:bg-white/10"
      >
        Sign out
      </button>
    </PageHeader>
  );
}
