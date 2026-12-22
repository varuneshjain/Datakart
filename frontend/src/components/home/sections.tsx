import Link from "next/link";
import type { ReactNode } from "react";

const MARKETPLACES = [
  ["Amazon", "#F08A4B"],
  ["Flipkart", "#5BA4E6"],
  ["Meesho", "#C0559A"],
  ["Myntra", "#E0567A"],
  ["Blinkit", "#E3B21B"],
  ["Zepto", "#7C5CD6"],
];

// Units sold per month in the synthetic demo data, June to November 2026.
const MONTHLY_UNITS = [
  ["Jun", 486], ["Jul", 524], ["Aug", 606], ["Sep", 850], ["Oct", 1020], ["Nov", 773],
] as const;
const MOST_UNITS = Math.max(...MONTHLY_UNITS.map(([, units]) => units));

export function MarketplaceStrip() {
  const names = (hidden: boolean) =>
    MARKETPLACES.map(([name, colour]) => (
      <span
        key={`${name}-${hidden}`}
        aria-hidden={hidden || undefined}
        className="flex items-center gap-2.5 pr-14 font-display text-[22px] font-semibold whitespace-nowrap"
      >
        <span aria-hidden="true" className="size-2.5 rounded-full" style={{ background: colour }} />
        {name}
      </span>
    ));

  return (
    <section aria-label="Marketplaces" className="overflow-hidden border-b border-line bg-white">
      <div className="flex items-center gap-6 py-6">
        <span className="flex-none pl-8 text-sm whitespace-nowrap text-muted">Built for sellers on</span>
        <div className="min-w-0 flex-1 overflow-hidden [mask-image:linear-gradient(90deg,transparent,#000_6%,#000_94%,transparent)]">
          <div className="marquee flex w-max">
            {names(false)}
            {names(true)}
          </div>
        </div>
      </div>
    </section>
  );
}

function FeatureCard({
  preview,
  title,
  note,
  delay,
  children,
}: {
  preview: ReactNode;
  title: string;
  note: string;
  delay?: string;
  children: ReactNode;
}) {
  return (
    <div
      className="lift reveal flex flex-col gap-5 rounded-3xl border border-line bg-white p-6"
      style={delay ? { animationDelay: delay } : undefined}
    >
      <div className="flex h-[190px] flex-col justify-center gap-3.5 rounded-2xl bg-canvas p-5">{preview}</div>
      <div className="flex flex-col gap-2">
        <h3 className="text-[21px] font-semibold">{title}</h3>
        <p className="leading-relaxed text-muted">{children}</p>
        <span className="text-xs text-muted">{note}</span>
      </div>
    </div>
  );
}

export function Features() {
  return (
    <section id="features" className="mx-auto flex max-w-[1240px] flex-col gap-12 px-8 pt-28 pb-14">
      <div className="reveal flex flex-wrap items-end justify-between gap-6">
        <div className="flex min-w-0 flex-[1_1_520px] flex-col gap-3.5">
          <span className="text-sm font-semibold tracking-[0.08em] text-[#A3401B] uppercase">What you get</span>
          <h2 className="font-display text-4xl leading-[1.06] font-bold tracking-tight sm:text-5xl">
            Six dashboards&apos; worth of numbers. One answer.
          </h2>
        </div>
        <p className="min-w-0 flex-[1_1_360px] text-lg leading-relaxed text-muted">
          Stop copying exports into spreadsheets. MarketMind lines up every marketplace the same
          way, so the numbers can be compared.
        </p>
      </div>

      <div className="grid grid-cols-[repeat(auto-fit,minmax(300px,1fr))] gap-6">
        <FeatureCard
          title="Real profit, per product"
          note="Units sold per month, demo data"
          preview={
            <div className="flex h-full items-end gap-2.5" role="img" aria-label="Units sold rose from 486 in June to 1,020 in October 2026, then 773 in November">
              {MONTHLY_UNITS.map(([month, units], index) => (
                <div key={month} className="flex flex-1 flex-col items-center gap-2">
                  <span className="text-xs font-semibold">{units}</span>
                  <div
                    className={`grow w-full rounded-t-lg rounded-b ${month === "Oct" ? "bg-navy" : "bg-accent"}`}
                    style={{ height: `${Math.round((units / MOST_UNITS) * 100)}px`, animationDelay: `${index * 0.08}s` }}
                  />
                  <span className="text-xs text-muted">{month}</span>
                </div>
              ))}
            </div>
          }
        >
          Revenue after GST, returns, commission and shipping, for every product on every marketplace.
        </FeatureCard>

        <FeatureCard
          title="Stock alerts before the shelf is empty"
          note="Example from demo data"
          delay=".1s"
          preview={
            <>
              <div className="flex items-center justify-between gap-3">
                <div className="flex min-w-0 items-center gap-3">
                  <span aria-hidden="true" className="flex size-10 flex-none items-center justify-center rounded-xl bg-[#FDE7D8]">
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#A3401B" strokeWidth="2" strokeLinecap="round"><path d="M12 3l9 16H3z" /><path d="M12 10v4M12 17h.01" /></svg>
                  </span>
                  <div className="min-w-0">
                    <div className="text-[15px] font-semibold">Urban Khadi Kurta</div>
                    <div className="text-[13px] text-muted">Mustard · S</div>
                  </div>
                </div>
                <span className="flex-none rounded-full bg-[#FDE7D8] px-2.5 py-1.5 text-xs font-semibold text-[#8A3415]">Low stock</span>
              </div>
              <div className="h-2.5 overflow-hidden rounded-full bg-line">
                <div className="drain h-full w-[18%] rounded-full bg-[#D4622B]" />
              </div>
              <div className="flex justify-between text-[13px] text-muted">
                <span>9 left</span>
                <span>Runs out in about 22 days</span>
              </div>
            </>
          }
        >
          Forecasts by size and colour show which variants will run out, and when to reorder.
        </FeatureCard>

        <FeatureCard
          title="Advice that shows its working"
          note="Example from demo data"
          delay=".2s"
          preview={
            <>
              <div className="flex items-center gap-2.5">
                <span aria-hidden="true" className="flex size-9 items-center justify-center rounded-full bg-[#0E6464]">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" strokeWidth="2.4" strokeLinecap="round"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
                </span>
                <span className="font-semibold">Make more Ethnic Sets</span>
              </div>
              <p className="text-sm leading-normal text-muted">
                Sales rose 165% this festive season compared with last year.
              </p>
              <div className="flex flex-wrap gap-2">
                <span className="rounded-full bg-[#DDF3F1] px-2.5 py-1.5 text-xs font-semibold text-[#0B5555]">Confidence: medium</span>
                <span className="rounded-full bg-accent-soft px-2.5 py-1.5 text-xs font-semibold">Sep–Nov, 2026 vs 2025</span>
              </div>
            </>
          }
        >
          Every suggestion comes with the numbers behind it and how sure we are. You decide.
        </FeatureCard>
      </div>
    </section>
  );
}

const STEPS = [
  { colour: "#A3401B", title: "Upload your reports", text: "CSV or Excel exports from each marketplace's seller panel. Or start with demo data." },
  { colour: "#0E6464", title: "We line them up", text: "Orders, returns, fees and stock are matched by product and date, across every marketplace." },
  { colour: "#1F3B73", title: "Act on clear advice", text: "Restock, reprice or make more, with the numbers behind each idea. Nothing changes until you say so." },
];

export function HowItWorks() {
  return (
    <section id="how" className="mx-auto flex max-w-[1240px] flex-col gap-12 px-8 py-14">
      <div className="reveal flex max-w-[620px] flex-col gap-3.5">
        <span className="text-sm font-semibold tracking-[0.08em] text-[#0E6464] uppercase">How it works</span>
        <h2 className="font-display text-4xl leading-[1.08] font-bold sm:text-[44px]">
          From messy exports to clear next steps
        </h2>
      </div>
      <div className="relative">
        <div aria-hidden="true" className="absolute top-8 right-[34%] left-10 hidden border-t-2 border-dashed border-[#C9D6EA] lg:block" />
        <ol className="relative grid grid-cols-[repeat(auto-fit,minmax(260px,1fr))] gap-8">
        {STEPS.map((step, index) => (
          <li key={step.title} className="reveal relative flex flex-col gap-3.5" style={{ animationDelay: `${index * 0.1}s` }}>
            <span
              className="flex size-16 items-center justify-center rounded-full font-display text-[26px] font-bold text-white shadow-[0_0_0_8px_var(--color-canvas)]"
              style={{ background: step.colour }}
            >
              {index + 1}
            </span>
            <h3 className="text-[21px] font-semibold">{step.title}</h3>
            <p className="leading-relaxed text-muted">{step.text}</p>
          </li>
        ))}
        </ol>
      </div>
    </section>
  );
}

export function CallToAction() {
  return (
    <section className="mx-auto w-full max-w-[1240px] px-8 pt-14 pb-24">
      <div className="reveal relative flex flex-wrap items-center justify-between gap-8 overflow-hidden rounded-[32px] bg-navy px-8 py-16 text-white sm:px-14 sm:py-[72px]">
        <div aria-hidden="true" className="drift absolute -top-[90px] -right-[60px] size-[280px] rounded-full bg-[#A3401B] opacity-55" />
        <div aria-hidden="true" className="drift absolute right-[180px] -bottom-[110px] size-[200px] rounded-full bg-[#0E6464] opacity-60 [animation-delay:-3s]" />
        <div aria-hidden="true" className="drift absolute -bottom-10 -left-[30px] size-[120px] rounded-full bg-[#7A5200] opacity-60 [animation-delay:-6s]" />
        <div className="relative flex min-w-0 flex-[1_1_460px] flex-col gap-4">
          <h2 className="font-display text-4xl leading-[1.08] font-bold sm:text-[44px]">See your best sellers in minutes</h2>
          <p className="max-w-[520px] text-lg leading-relaxed text-[#C9D6EA]">
            Create a free account, add your business, and explore with demo data before you
            upload your own.
          </p>
        </div>
        <Link href="/sign-up" className="relative rounded-full bg-white px-[30px] py-[18px] text-[17px] font-semibold text-navy">
          Create your free account
        </Link>
      </div>
    </section>
  );
}

export function Footer({ children }: { children?: ReactNode }) {
  return (
    <footer className="border-t border-line bg-white">
      <div className="mx-auto flex max-w-[1240px] flex-wrap items-center justify-between gap-4 p-8">
        <span className="flex items-center gap-2.5 font-display font-semibold">
          <span aria-hidden="true" className="flex size-7 items-center justify-center rounded-lg bg-navy text-[15px] text-white">M</span>
          MarketMind AI
        </span>
        <nav aria-label="Footer" className="flex flex-wrap gap-2 text-sm text-muted">
          <a href="#features" className="px-3 py-2.5 hover:text-navy">Features</a>
          <a href="#how" className="px-3 py-2.5 hover:text-navy">How it works</a>
          <Link href="/sign-in" className="px-3 py-2.5 hover:text-navy">Sign in</Link>
        </nav>
        <span className="text-[13px] text-muted">© 2026 MarketMind AI. Figures shown are synthetic demo data.</span>
      </div>
      {children}
    </footer>
  );
}
