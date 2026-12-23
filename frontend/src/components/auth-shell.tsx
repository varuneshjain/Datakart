import type { ReactNode } from "react";

import { Hoodie, Jacket, Kurta } from "@/components/home/garments";
import { PageHeader } from "@/components/ui";

/**
 * Sign in, sign up and similar pages: the form in a white tile, and on wide
 * screens a small bento of what the app does, in the home page colours.
 */
export function AuthShell({ children }: { children: ReactNode }) {
  return (
    <>
      <PageHeader />
      <main className="mx-auto grid w-full max-w-6xl flex-1 gap-4 px-4 pt-4 pb-12 sm:px-6 lg:grid-cols-2">
        <section className="pop flex flex-col justify-center rounded-[28px] bg-white p-8 sm:p-10">
          <div className="mx-auto w-full max-w-sm">{children}</div>
        </section>

        <div aria-hidden="true" className="hidden grid-cols-2 gap-4 lg:grid">
          <div className="pop tile relative col-span-2 flex min-h-64 flex-col justify-end overflow-hidden rounded-[28px] bg-rust p-8 text-white">
            <div className="bob absolute top-6 right-8 h-44 w-40">
              <Jacket />
            </div>
            <p className="relative max-w-64 font-display text-3xl leading-tight font-bold">
              See profit, not just sales.
            </p>
          </div>
          <div
            className="pop tile relative flex min-h-52 flex-col justify-end overflow-hidden rounded-[28px] bg-teal p-6 text-white"
            style={{ animationDelay: "0.08s" }}
          >
            <div className="bob absolute top-4 right-4 h-28 w-24 [animation-delay:1s]">
              <Kurta />
            </div>
            <p className="relative font-display text-xl font-semibold">Six marketplaces, one place</p>
          </div>
          <div
            className="pop tile relative flex min-h-52 flex-col justify-end overflow-hidden rounded-[28px] bg-indigo p-6 text-white"
            style={{ animationDelay: "0.16s" }}
          >
            <div className="bob absolute top-4 right-4 h-28 w-24 [animation-delay:2s]">
              <Hoodie />
            </div>
            <p className="relative font-display text-xl font-semibold">Know what to restock</p>
          </div>
          <div
            className="pop tile col-span-2 flex items-center rounded-[28px] bg-amber p-6 text-amber-ink"
            style={{ animationDelay: "0.24s" }}
          >
            <p className="font-display text-xl font-semibold">Amazon · Flipkart · Meesho · Myntra · Blinkit · Zepto</p>
          </div>
        </div>
      </main>
    </>
  );
}
