"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { AppHeader, useSignOut } from "@/components/app-header";
import { Alert, Button, TextField } from "@/components/ui";
import { callApi, errorMessage, loadMe, SignedOutError, type Me } from "@/lib/api";

type State =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; me: Me };


export function Dashboard() {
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
      <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-12">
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
              className="rounded-md border border-line bg-white px-4 py-2 text-sm font-medium hover:bg-accent-soft"
            >
              Try again
            </button>
          </div>
        )}
        {state.kind === "ready" &&
          (state.me.full_name && state.me.organizations.length > 0 ? (
            <Welcome me={state.me} />
          ) : (
            <Setup me={state.me} onDone={reload} onError={handleError} />
          ))}
      </main>
    </>
  );
}

function Welcome({ me }: { me: Me }) {
  const organization = me.organizations[0];
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-semibold">Welcome, {me.full_name}</h1>
        <p className="mt-2 text-muted">
          {organization.name} · {organization.role}
        </p>
      </div>
      <section className="rounded-xl border border-line bg-white p-6">
        <h2 className="text-lg font-semibold">No sales data yet</h2>
        <p className="mt-1 text-muted">
          Demo data and CSV imports come in the next steps. Your dashboard will
          fill in once data is added.
        </p>
      </section>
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
    <div className="max-w-md rounded-xl border border-line bg-white p-8">
      <form onSubmit={handleSubmit} className="space-y-5">
        <div>
          <h1 className="text-2xl font-semibold">Set up your account</h1>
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
