"use client";

import { useEffect, useState } from "react";

type Status = "checking" | "online" | "offline";

async function fetchStatus(): Promise<Status> {
  try {
    const response = await fetch("/api/v1/health", {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) return "offline";

    const data: { status?: string } = await response.json();
    return data.status === "ok" ? "online" : "offline";
  } catch {
    return "offline";
  }
}

const messages: Record<Status, string> = {
  checking: "Checking the backend…",
  online: "Backend is running",
  offline: "Backend is not responding",
};

const dotColors: Record<Status, string> = {
  checking: "bg-slate-400",
  online: "bg-green-600",
  offline: "bg-red-600",
};

export function BackendStatus() {
  const [status, setStatus] = useState<Status>("checking");

  useEffect(() => {
    let active = true;
    fetchStatus().then((result) => {
      if (active) setStatus(result);
    });
    return () => {
      active = false;
    };
  }, []);

  async function checkAgain() {
    setStatus("checking");
    setStatus(await fetchStatus());
  }

  return (
    <section className="mt-6 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line bg-white p-6">
      <p role="status" className="flex items-center gap-3 font-medium">
        <span
          aria-hidden="true"
          className={`size-2.5 rounded-full ${dotColors[status]}`}
        />
        {messages[status]}
      </p>
      <button
        type="button"
        onClick={checkAgain}
        disabled={status === "checking"}
        className="rounded-md border border-line px-4 py-2 text-sm font-medium hover:bg-accent-soft disabled:opacity-50"
      >
        Check again
      </button>
    </section>
  );
}