"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { AppHeader, useSignOut } from "@/components/app-header";
import { ChurnRisk } from "@/components/customers/churn-risk";
import { CustomerSegments } from "@/components/customers/customer-segments";
import { DemandForecast } from "@/components/forecast/demand-forecast";
import { ProductForecast } from "@/components/forecast/product-forecast";
import { StockPlan } from "@/components/forecast/stock-plan";
import { SalesOverview } from "@/components/overview/sales-overview";
import { CategoryAnalytics } from "@/components/products/category-analytics";
import { ProductDetail } from "@/components/products/product-detail";
import { Marketplaces } from "@/components/marketplaces/marketplaces";
import { PricingPage } from "@/components/products/pricing";
import { Recommendations } from "@/components/recommendations/recommendations";
import { ProductIntelligence } from "@/components/products/product-intelligence";
import { SalesAnalytics } from "@/components/sales/sales-analytics";
import { SettingsPage } from "@/components/settings/settings";
import { Alert, Button, TextField } from "@/components/ui";
import {
  callApi,
  errorMessage,
  loadMe,
  SignedOutError,
  type Me,
} from "@/lib/api";
import {
  pickBusiness,
  readChosenBusiness,
  saveChosenBusiness,
} from "@/lib/business";

type State =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; me: Me };

export function Dashboard({ view = "overview" }: { view?: View }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const signOut = useSignOut();

  const handleError = useCallback(
    (error: unknown) => {
      if (error instanceof SignedOutError) void signOut();
      else setState({ kind: "error", message: errorMessage(error) });
    },
    [signOut],
  );

  useEffect(() => {
    let active = true;
    loadMe()
      .then((me) => active && setState({ kind: "ready", me }))
      .catch((error) => active && handleError(error));
    return () => {
      active = false;
    };
  }, [handleError]);

  function reload() {
    setState({ kind: "loading" });
    loadMe()
      .then((me) => setState({ kind: "ready", me }))
      .catch(handleError);
  }

  return (
    <>
      <AppHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 pt-2 pb-12 sm:px-6">
        {state.kind === "loading" && (
          <p role="status" className="text-muted">
            Loading your account…
          </p>
        )}
        {state.kind === "error" && (
          <div className="max-w-md space-y-4">
            <Alert>{state.message}</Alert>
            <button
              type="button"
              onClick={reload}
              className="rounded-full border border-line bg-white px-5 py-2.5 text-sm font-semibold hover:bg-accent-soft"
            >
              Try again
            </button>
          </div>
        )}
        {state.kind === "ready" &&
          (state.me.full_name && state.me.organizations.length > 0 ? (
            <Welcome me={state.me} view={view} onSignedOut={signOut} />
          ) : (
            <Setup me={state.me} onDone={reload} onError={handleError} />
          ))}
      </main>
    </>
  );
}

type View = keyof typeof PAGES;

const PAGES = {
  overview: SalesOverview,
  sales: SalesAnalytics,
  products: ProductIntelligence,
  pricing: PricingPage,
  recommendations: Recommendations,
  marketplaces: Marketplaces,
  categories: CategoryAnalytics,
  product: ProductDetail,
  customers: CustomerSegments,
  churn: ChurnRisk,
  forecast: DemandForecast,
  forecast_products: ProductForecast,
  stock: StockPlan,
  settings: SettingsPage,
};

function Welcome({
  me,
  view,
  onSignedOut,
}: {
  me: Me;
  view: View;
  onSignedOut: () => void;
}) {
  const [chosenId, setChosenId] = useState(readChosenBusiness);
  const organization = pickBusiness(me.organizations, chosenId)!;
  const Page = PAGES[view];

  function choose(id: string) {
    setChosenId(id);
    saveChosenBusiness(id);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted">
          Welcome,{" "}
          <span className="font-semibold text-navy">{me.full_name}</span> ·{" "}
          {organization.name} · {organization.role} ·{" "}
          <Link
            href="/dashboard/settings"
            className="font-semibold text-indigo underline-offset-4 hover:underline"
          >
            Settings
          </Link>
        </p>
        {me.organizations.length > 1 && (
          <label className="flex items-center gap-2 text-sm">
            <span className="font-medium">Business</span>
            <select
              value={organization.id}
              onChange={(event) => choose(event.target.value)}
              className="rounded-full border border-line bg-white px-4 py-2.5"
            >
              {me.organizations.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <Page
        key={organization.id}
        organization={organization}
        onSignedOut={onSignedOut}
      />
    </div>
  );
}

function Setup({
  me,
  onDone,
  onError,
}: {
  me: Me;
  onDone: () => void;
  onError: (error: unknown) => void;
}) {
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      await callApi("/api/v1/me", {
        method: "PUT",
        body: JSON.stringify({ full_name: String(form.get("full_name")) }),
      });
      if (me.organizations.length === 0) {
        await callApi("/api/v1/organizations", {
          method: "POST",
          body: JSON.stringify({ name: String(form.get("organization")) }),
        });
      }
      onDone();
    } catch (error) {
      setBusy(false);
      onError(error);
    }
  }

  return (
    <div className="pop max-w-md rounded-[28px] bg-white p-8">
      <form onSubmit={handleSubmit} className="space-y-5">
        <div>
          <h1 className="font-display text-3xl font-bold">
            Set up your account
          </h1>
          <p className="mt-1 text-muted">Signed in as {me.email}</p>
        </div>
        <TextField
          label="Your name"
          name="full_name"
          defaultValue={me.full_name ?? ""}
          autoComplete="name"
          maxLength={100}
          required
        />
        {me.organizations.length === 0 && (
          <TextField
            label="Business name"
            name="organization"
            minLength={2}
            maxLength={100}
            required
          />
        )}
        <Button type="submit" disabled={busy}>
          {busy ? "Saving…" : "Continue"}
        </Button>
      </form>
    </div>
  );
}
