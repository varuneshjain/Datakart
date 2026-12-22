"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type ComponentType } from "react";

import { Hoodie, Jacket, Kurta, TShirt } from "./garments";

type Product = {
  label: string;
  category: string;
  background: string;
  swatch: string;
  Drawing: ComponentType;
  units: string;
  topMarketplace: string;
  revenue: string;
  returnRate: string;
};

// A fixed example from the synthetic demo data (consumer orders,
// 01/06/2025 to 30/11/2026). The dashboard will calculate live numbers.
const PRODUCTS: Product[] = [
  { label: "Puffer jacket", category: "Jackets", background: "#A3401B", swatch: "#F08A4B", Drawing: Jacket, units: "556", topMarketplace: "Myntra", revenue: "₹17.2L", returnRate: "15.3%" },
  { label: "Kurta", category: "Kurtas", background: "#0E6464", swatch: "#46C2B8", Drawing: Kurta, units: "781", topMarketplace: "Myntra", revenue: "₹8.1L", returnRate: "14.7%" },
  { label: "Hoodie", category: "Hoodies", background: "#1F3B73", swatch: "#7C9BE0", Drawing: Hoodie, units: "574", topMarketplace: "Myntra", revenue: "₹7.0L", returnRate: "12.0%" },
  { label: "T-shirt", category: "T-shirts", background: "#7A5200", swatch: "#F4C653", Drawing: TShirt, units: "649", topMarketplace: "Myntra", revenue: "₹3.5L", returnRate: "8.3%" },
];

const SECONDS_PER_PRODUCT = 3.8;

const glass =
  "absolute rounded-[18px] border border-white/30 bg-white/15 px-[18px] py-4 shadow-[0_12px_32px_rgb(0_0_0/0.12)] backdrop-blur-md";

export function Hero() {
  const [active, setActive] = useState(0);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const reduceMotion = useRef(false);

  function startTimer() {
    if (timer.current) clearInterval(timer.current);
    if (reduceMotion.current) return;
    timer.current = setInterval(
      () => setActive((current) => (current + 1) % PRODUCTS.length),
      SECONDS_PER_PRODUCT * 1000,
    );
  }

  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => {
      reduceMotion.current = query.matches;
      startTimer();
    };
    update();
    query.addEventListener("change", update);
    return () => {
      query.removeEventListener("change", update);
      if (timer.current) clearInterval(timer.current);
    };
  }, []);

  function choose(index: number) {
    setActive(index);
    startTimer();
  }

  const product = PRODUCTS[active];

  return (
    <section
      className="overflow-hidden text-white transition-colors duration-[900ms]"
      style={{ backgroundColor: product.background }}
    >
      <header className="mx-auto flex max-w-[1240px] flex-wrap items-center justify-between gap-4 px-8 py-6">
        <Link href="/" className="flex items-center gap-3">
          <span aria-hidden="true" className="flex size-10 items-center justify-center rounded-[10px] bg-white font-display text-xl font-bold text-navy">
            M
          </span>
          <span className="font-display text-xl font-semibold">MarketMind AI</span>
        </Link>
        <nav aria-label="Main" className="flex flex-wrap items-center gap-2 text-[15px] font-medium">
          <a href="#features" className="px-3.5 py-2.5 hover:text-accent-soft">Features</a>
          <a href="#how" className="px-3.5 py-2.5 hover:text-accent-soft">How it works</a>
          <Link href="/sign-in" className="px-3.5 py-2.5 hover:text-accent-soft">Sign in</Link>
          <Link href="/sign-up" className="rounded-full bg-white px-[18px] py-2.5 font-semibold text-navy">
            Create account
          </Link>
        </nav>
      </header>

      <div className="mx-auto flex max-w-[1240px] flex-wrap items-center gap-10 px-8 pt-8 pb-[72px]">
        <div className="flex min-w-0 flex-[1_1_380px] flex-col gap-6">
          <p className="rise text-sm font-semibold tracking-[0.08em] uppercase opacity-85">
            For clothing brands on Amazon, Flipkart, Meesho, Myntra, Blinkit and Zepto
          </p>
          <h1 className="rise font-display text-5xl leading-[1.02] font-bold tracking-tight [animation-delay:.1s] sm:text-[64px]">
            Know what sells.
            <br />
            Before it sells out.
          </h1>
          <p className="rise max-w-[480px] text-[19px] leading-relaxed opacity-90 [animation-delay:.2s]">
            Every marketplace&apos;s orders, returns and stock in one place, with
            plain-language advice on what to make more of, restock or reprice.
          </p>
          <div className="rise flex flex-wrap gap-3 [animation-delay:.3s]">
            <Link href="/sign-up" className="rounded-full bg-white px-[26px] py-[15px] font-semibold text-navy">
              Start free
            </Link>
            <a href="#how" className="rounded-full border-[1.5px] border-white/60 px-[26px] py-[15px] font-semibold">
              See how it works
            </a>
          </div>
          <div className="rise flex flex-col gap-2.5 [animation-delay:.4s]">
            <span className="text-[13px] opacity-80">Choose a product</span>
            <div role="group" aria-label="Choose a product" className="flex flex-wrap gap-2.5">
              {PRODUCTS.map((item, index) => (
                <button
                  key={item.label}
                  type="button"
                  onClick={() => choose(index)}
                  aria-pressed={index === active}
                  className={`flex min-h-11 cursor-pointer items-center gap-2 rounded-full border-[1.5px] py-2 pr-3.5 pl-2 text-sm font-medium ${
                    index === active ? "border-white bg-white/20" : "border-white/35"
                  }`}
                >
                  <span aria-hidden="true" className="size-[26px] rounded-full border-2 border-white" style={{ background: item.swatch }} />
                  {item.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="relative flex h-[460px] min-w-0 flex-[1_1_360px] items-center justify-center">
          <div aria-hidden="true" className="absolute size-[380px] rounded-full bg-white/12" />
          <div aria-hidden="true" className="absolute size-[270px] rounded-full bg-white/10" />
          <div className="bob relative h-[340px] w-[300px]">
            {PRODUCTS.map(({ label, Drawing }, index) => (
              <div
                key={label}
                aria-hidden={index !== active}
                className="absolute inset-0 transition-[opacity,transform] duration-700 ease-[cubic-bezier(.2,.7,.2,1)]"
                style={
                  index === active
                    ? { opacity: 1, transform: "none" }
                    : { opacity: 0, transform: "translateY(40px) rotate(-8deg) scale(.9)" }
                }
              >
                <Drawing />
              </div>
            ))}
          </div>

          <div className={`${glass} top-[18px] right-0 w-[210px]`} aria-live="polite">
            <div className="text-[13px] opacity-85">{product.category} · units sold</div>
            <div className="font-display text-[34px] font-bold">{product.units}</div>
            <div className="text-[13px] opacity-85">Top: {product.topMarketplace}</div>
          </div>
          <div className={`${glass} bottom-16 left-0 w-[200px]`}>
            <div className="text-[13px] opacity-85">Revenue</div>
            <div className="font-display text-3xl font-bold">{product.revenue}</div>
            <div className="text-[13px] opacity-85">Returns {product.returnRate}</div>
          </div>
          <div className="absolute right-3 bottom-0 rounded-full bg-black/20 px-3.5 py-2 text-xs font-semibold tracking-[0.06em]">
            SYNTHETIC DEMO DATA · 18 MONTHS
          </div>
        </div>
      </div>
    </section>
  );
}
