"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback } from "react";

import { PageHeader } from "@/components/ui";
import { createClient } from "@/lib/supabase/client";

const LINKS = [
  { href: "/dashboard", label: "Overview" },
  { href: "/dashboard/import", label: "Import data" },
];

export function useSignOut() {
  const router = useRouter();
  return useCallback(async () => {
    await createClient().auth.signOut();
    router.replace("/sign-in");
    router.refresh();
  }, [router]);
}

export function AppHeader() {
  const path = usePathname();
  const signOut = useSignOut();
  return (
    <PageHeader>
      <nav aria-label="App" className="flex items-center gap-1">
        {LINKS.map((link) => (
          <Link
            key={link.href}
            href={link.href}
            aria-current={path === link.href ? "page" : undefined}
            className={`rounded-md px-3 py-1.5 text-sm ${
              path === link.href ? "bg-white/15 font-medium" : "hover:bg-white/10"
            }`}
          >
            {link.label}
          </Link>
        ))}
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
