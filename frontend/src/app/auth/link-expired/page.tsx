import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/ui";

export const metadata: Metadata = { title: "Link expired · MarketMind AI" };

export default function Page() {
  return (
    <>
      <PageHeader />
      <main className="mx-auto w-full max-w-md flex-1 px-6 py-16">
        <div className="space-y-4 rounded-xl border border-line bg-white p-8">
          <h1 className="text-2xl font-semibold">This link did not work</h1>
          <p className="text-muted">
            It may have expired, been used already, or been opened in a
            different browser from the one you signed up in.
          </p>
          <Link href="/sign-in" className="inline-block font-medium text-navy underline">
            Go to sign in
          </Link>
        </div>
      </main>
    </>
  );
}
