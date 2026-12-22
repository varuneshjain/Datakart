import { createClient } from "@/lib/supabase/client";

export type Organization = { id: string; name: string; role: string };
export type Me = {
  email: string | null;
  full_name: string | null;
  organizations: Organization[];
};

export class SignedOutError extends Error {}

/** Calls the backend with the signed-in user's login token. */
export async function callApi(
  path: string,
  init: RequestInit = {},
  timeoutSeconds = 10,
): Promise<Response> {
  const { data } = await createClient().auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new SignedOutError();

  // A file upload sets its own content type.
  const isJson = !(init.body instanceof FormData);
  const response = await fetch(path, {
    ...init,
    headers: {
      ...init.headers,
      Authorization: `Bearer ${token}`,
      ...(isJson ? { "Content-Type": "application/json" } : {}),
    },
    signal: AbortSignal.timeout(timeoutSeconds * 1000),
  });
  if (response.status === 401) throw new SignedOutError();
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.message ?? "Something went wrong. Please try again.");
  }
  return response;
}

export async function loadMe(): Promise<Me> {
  return (await callApi("/api/v1/me")).json();
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error && error.name !== "TimeoutError" && error.message) {
    return error.message;
  }
  return "The server did not respond. Check that the backend is running.";
}
