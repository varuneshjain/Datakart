import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";

export function PageHeader({ children }: { children?: ReactNode }) {
  return (
    <header>
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-5 sm:px-6">
        <Link href="/" className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className="flex size-10 items-center justify-center rounded-xl bg-navy font-display text-xl font-bold text-white"
          >
            M
          </span>
          <span className="hidden font-display text-xl font-semibold sm:inline">MarketMind AI</span>
        </Link>
        <div className="flex flex-wrap items-center gap-2">{children}</div>
      </div>
    </header>
  );
}

export function TextField({
  label,
  ...props
}: { label: string } & ComponentProps<"input">) {
  return (
    <label className="block">
      <span className="text-sm font-medium">{label}</span>
      <input
        {...props}
        className="mt-1.5 block w-full rounded-2xl border border-line bg-canvas px-4 py-3 outline-none focus:border-accent focus:bg-white focus:ring-4 focus:ring-accent-soft"
      />
    </label>
  );
}

export function Button(props: ComponentProps<"button">) {
  return (
    <button
      {...props}
      className="w-full rounded-full bg-navy px-5 py-3.5 font-semibold text-white hover:bg-navy/90 disabled:opacity-60"
    />
  );
}

export function Alert({ children }: { children: ReactNode }) {
  return (
    <p
      role="alert"
      className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
    >
      {children}
    </p>
  );
}
