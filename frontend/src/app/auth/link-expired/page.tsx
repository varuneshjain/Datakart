import type { Metadata } from "next";
import Link from "next/link";

import { AuthShell } from "@/components/auth-shell";

export const metadata: Metadata = { title: "Link expired · MarketMind AI" };

export default function Page() {
  return (
    <AuthShell>
      <div className="space-y-4">
        <h1 className="font-display text-3xl font-bold">This link did not work</h1>
        <p className="text-muted">
          It may have expired, been used already, or been opened in a different browser from the one you signed up
          in.
        </p>
        <Link
          href="/sign-in"
          className="inline-block rounded-full bg-navy px-6 py-3 font-semibold text-white hover:bg-navy/90"
        >
          Go to sign in
        </Link>
      </div>
    </AuthShell>
  );
}
