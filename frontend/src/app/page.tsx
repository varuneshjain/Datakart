import { BackendStatus } from "@/components/backend-status";

const marketplaces = [
  "Amazon",
  "Flipkart",
  "Meesho",
  "Myntra",
  "Blinkit",
  "Zepto",
];

export default function HomePage() {
  return (
    <>
      <header className="bg-navy text-white">
        <div className="mx-auto flex max-w-5xl items-center gap-3 px-6 py-4">
          <span
            aria-hidden="true"
            className="flex size-9 items-center justify-center rounded-lg bg-accent font-semibold text-navy"
          >
            M
          </span>
          <span className="text-lg font-semibold">MarketMind AI</span>
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-16">
        <h1 className="max-w-2xl text-4xl font-semibold tracking-tight sm:text-5xl">
          All your marketplace sales in one dashboard
        </h1>
        <p className="mt-5 max-w-xl text-lg leading-8 text-muted">
          See which clothing products sell, which ones make a profit, and what
          to restock next.
        </p>

        <section className="mt-12 rounded-xl border border-line bg-white p-6">
          <h2 className="text-lg font-semibold">Planned marketplaces</h2>
          <p className="mt-1 text-muted">
            None of these are connected yet. The first version will use demo
            data and CSV files.
          </p>
          <ul className="mt-5 flex flex-wrap gap-2">
            {marketplaces.map((name) => (
              <li
                key={name}
                className="rounded-md bg-accent-soft px-3 py-1.5 text-sm font-medium"
              >
                {name}
              </li>
            ))}
          </ul>
        </section>

        <BackendStatus />
      </main>
    </>
  );
}