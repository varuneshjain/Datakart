"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Alert, Button, TextField } from "@/components/ui";
import { createClient } from "@/lib/supabase/client";

type Mode = "sign-in" | "sign-up";

const MIN_PASSWORD_LENGTH = 8;

const OFFLINE_MESSAGE =
  "Could not reach the sign-in service. Check your internet connection and try again.";

function isOffline(error: { name?: string; status?: number }): boolean {
  return error.name === "AuthRetryableFetchError" || error.status === 0;
}

const text = {
  "sign-in": {
    title: "Sign in",
    button: "Sign in",
    busy: "Signing in…",
    switchText: "New to MarketMind AI?",
    switchLink: "Create an account",
    switchHref: "/sign-up",
  },
  "sign-up": {
    title: "Create your account",
    button: "Create account",
    busy: "Creating account…",
    switchText: "Already have an account?",
    switchLink: "Sign in",
    switchHref: "/sign-in",
  },
};

export function AuthForm({ mode }: { mode: Mode }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const t = text[mode];

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const email = String(form.get("email")).trim();
    const password = String(form.get("password"));

    setError(null);
    setBusy(true);
    const supabase = createClient();

    if (mode === "sign-up") {
      const { error } = await supabase.auth.signUp({
        email,
        password,
        options: { emailRedirectTo: `${window.location.origin}/auth/callback` },
      });
      setBusy(false);
      if (error) setError(isOffline(error) ? OFFLINE_MESSAGE : error.message);
      else setSentTo(email);
      return;
    }

    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) {
      setBusy(false);
      if (isOffline(error)) setError(OFFLINE_MESSAGE);
      else if (error.code === "email_not_confirmed")
        setError("Please confirm your email first. Check your inbox for the link.");
      else setError("The email or password is not correct.");
      return;
    }
    router.replace("/dashboard");
    router.refresh();
  }

  if (sentTo) {
    return (
      <div className="space-y-3">
        <h1 className="font-display text-3xl font-bold">Check your email</h1>
        <p className="text-muted">
          We sent a confirmation link to <strong>{sentTo}</strong>. Open it on
          this computer to finish creating your account.
        </p>
        <p className="text-sm text-muted">
          No email after a few minutes? Check your spam folder.
        </p>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      <h1 className="font-display text-3xl font-bold">{t.title}</h1>
      {error && <Alert>{error}</Alert>}
      <TextField
        label="Email"
        name="email"
        type="email"
        autoComplete="email"
        required
      />
      <TextField
        label="Password"
        name="password"
        type="password"
        autoComplete={mode === "sign-up" ? "new-password" : "current-password"}
        minLength={mode === "sign-up" ? MIN_PASSWORD_LENGTH : undefined}
        required
      />
      {mode === "sign-up" && (
        <p className="-mt-3 text-sm text-muted">
          At least {MIN_PASSWORD_LENGTH} characters.
        </p>
      )}
      <Button type="submit" disabled={busy}>
        {busy ? t.busy : t.button}
      </Button>
      <p className="text-center text-sm text-muted">
        {t.switchText}{" "}
        <Link href={t.switchHref} className="font-medium text-navy underline">
          {t.switchLink}
        </Link>
      </p>
    </form>
  );
}
