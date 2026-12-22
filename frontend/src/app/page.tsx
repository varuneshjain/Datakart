import { BackendStatus } from "@/components/backend-status";
import { Hero } from "@/components/home/hero";
import {
  CallToAction,
  Features,
  Footer,
  HowItWorks,
  MarketplaceStrip,
} from "@/components/home/sections";

export default function HomePage() {
  return (
    <>
      <main className="flex-1">
        <Hero />
        <MarketplaceStrip />
        <Features />
        <HowItWorks />
        <CallToAction />
      </main>
      <Footer>
        {/* Shown only while developing, to check the backend is running. */}
        {process.env.NODE_ENV === "development" && (
          <div className="mx-auto max-w-[1240px] px-8 pb-8">
            <BackendStatus />
          </div>
        )}
      </Footer>
    </>
  );
}
