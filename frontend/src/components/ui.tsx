import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";

export function PageHeader({ children }: { children?: ReactNode }) {
  return (
    <header className="bg-navy text-white">
      <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-4 sm:px-6">
        <Link href="/" className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className="flex size-9 items-center justify-center rounded-lg bg-accent font-semibold text-navy"
          >
            M
          </span>
          <span className="hidden text-lg font-semibold sm:inline">MarketMind AI</span>
        </Link>
        <div className="flex items-center gap-2 sm:gap-3">{children}</div>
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
        className="mt-1 block w-full rounded-md border border-line bg-white px-3 py-2 outline-none focus:border-accent focus:ring-2 focus:ring-accent-soft"
      />
    </label>
  );
}

export function Button(props: ComponentProps<"button">) {
  return (
    <button
      {...props}
      className="w-full rounded-md bg-navy px-4 py-2.5 font-medium text-white hover:bg-navy/90 disabled:opacity-60"
    />
  );
}

export function Alert({ children }: { children: ReactNode }) {
  return (
    <p
      role="alert"
      className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800"
    >
      {children}
    </p>
  );
}
