import type { Metadata } from "next";

import { AuthForm } from "@/components/auth-form";
import { PageHeader } from "@/components/ui";

export const metadata: Metadata = { title: "Sign in · MarketMind AI" };

export default function Page() {
  return (
    <>
      <PageHeader />
      <main className="mx-auto w-full max-w-md flex-1 px-6 py-16">
        <div className="rounded-xl border border-line bg-white p-8">
          <AuthForm mode="sign-in" />
        </div>
      </main>
    </>
  );
}
