"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { StockSettingsSection } from "@/components/settings/stock-settings";
import { Alert } from "@/components/ui";
import {
  callApi,
  errorMessage,
  loadMe,
  SignedOutError,
  type Organization,
} from "@/lib/api";

type Role = "owner" | "admin" | "analyst" | "viewer";

type Member = {
  user_id: string;
  full_name: string | null;
  email: string | null;
  role: Role;
  joined_at: string;
};

type MembersReport = {
  organization: { id: string; name: string };
  my_role: Role;
  me: string;
  can_manage: boolean;
  can_rename: boolean;
  members: Member[];
};

const ROLES: { id: Role; label: string; what: string }[] = [
  {
    id: "owner",
    label: "Owner",
    what: "everything, including owners and admins",
  },
  {
    id: "admin",
    label: "Admin",
    what: "imports, members (analysts and viewers) and the business name",
  },
  {
    id: "analyst",
    label: "Analyst",
    what: "reads every page, exports, decides on advice",
  },
  { id: "viewer", label: "Viewer", what: "reads every page only" },
];

/** Roles this user may give, by the same rules the database enforces. */
function givable(myRole: Role): Role[] {
  return myRole === "owner"
    ? ["owner", "admin", "analyst", "viewer"]
    : ["analyst", "viewer"];
}

const field =
  "w-full rounded-full border border-line bg-canvas px-4 py-2.5 outline-none focus:border-accent focus:bg-white";
const primary =
  "rounded-full bg-navy px-5 py-2.5 text-sm font-semibold text-white hover:bg-navy/90 disabled:opacity-50";
const secondary =
  "rounded-full border border-line px-4 py-2 text-sm hover:bg-accent-soft disabled:opacity-50";

export function SettingsPage({
  organization,
  onSignedOut,
}: {
  organization: Organization;
  onSignedOut: () => void;
}) {
  const [report, setReport] = useState<MembersReport | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const fail = useCallback(
    (error: unknown): string => {
      if (error instanceof SignedOutError) onSignedOut();
      return errorMessage(error);
    },
    [onSignedOut],
  );

  const load = useCallback(() => {
    callApi(`/api/v1/organizations/${organization.id}/members`)
      .then((response) => response.json() as Promise<MembersReport>)
      .then((data) => {
        setReport(data);
        setLoadError(null);
      })
      .catch((error) => setLoadError(fail(error)));
  }, [organization.id, fail]);

  useEffect(load, [load]);

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm font-semibold tracking-wide text-muted uppercase">
          Settings
        </p>
        <h1 className="mt-1 font-display text-3xl font-bold sm:text-4xl">
          You and your business
        </h1>
      </div>
      <Profile fail={fail} />
      {loadError && <Alert>{loadError}</Alert>}
      {!report && !loadError && (
        <p role="status" className="text-muted">
          Loading…
        </p>
      )}
      {report && (
        <>
          <BusinessName report={report} fail={fail} />
          <StockSettingsSection organizationId={organization.id} fail={fail} />
          <Members
            report={report}
            onChanged={setReport}
            onReload={load}
            fail={fail}
          />
        </>
      )}
    </div>
  );
}

function Section({
  title,
  note,
  children,
}: {
  title: string;
  note?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="pop space-y-4 rounded-[28px] bg-white p-6">
      <div>
        <h2 className="font-display text-xl font-semibold">{title}</h2>
        {note && <p className="mt-1 text-sm text-muted">{note}</p>}
      </div>
      {children}
    </section>
  );
}

function Profile({ fail }: { fail: (error: unknown) => string }) {
  const [email, setEmail] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [saved, setSaved] = useState("");
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    loadMe()
      .then((me) => {
        if (!active) return;
        setEmail(me.email);
        setName(me.full_name ?? "");
        setSaved(me.full_name ?? "");
      })
      .catch((error) => active && setProblem(fail(error)));
    return () => {
      active = false;
    };
  }, [fail]);

  async function save(event: FormEvent) {
    event.preventDefault();
    setState("saving");
    setProblem(null);
    try {
      await callApi("/api/v1/me", {
        method: "PUT",
        body: JSON.stringify({ full_name: name.trim() }),
      });
      setSaved(name.trim());
      setState("saved");
    } catch (error) {
      setProblem(fail(error));
      setState("idle");
    }
  }

  return (
    <Section
      title="Your profile"
      note="Your name is shown to the other members of your businesses."
    >
      <form onSubmit={save} className="flex flex-wrap items-end gap-3">
        <label className="w-full max-w-sm text-sm">
          <span className="mb-1 block text-xs text-muted">Your name</span>
          <input
            value={name}
            required
            maxLength={100}
            onChange={(event) => {
              setName(event.target.value);
              setState("idle");
            }}
            className={field}
          />
        </label>
        <button
          type="submit"
          disabled={state === "saving" || !name.trim() || name.trim() === saved}
          className={primary}
        >
          {state === "saving" ? "Saving…" : "Save name"}
        </button>
        {state === "saved" && (
          <span role="status" className="text-sm text-teal">
            Saved.
          </span>
        )}
      </form>
      <p className="text-sm">
        <span className="text-muted">Email: </span>
        {email ?? "…"}{" "}
        <span className="text-muted">
          (your sign-in; it cannot be changed here)
        </span>
      </p>
      {problem && <Alert>{problem}</Alert>}
    </Section>
  );
}

function BusinessName({
  report,
  fail,
}: {
  report: MembersReport;
  fail: (error: unknown) => string;
}) {
  const [name, setName] = useState(report.organization.name);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const changed = name.trim() !== report.organization.name;

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      await callApi(`/api/v1/organizations/${report.organization.id}`, {
        method: "PATCH",
        body: JSON.stringify({ name: name.trim() }),
      });
      // The name appears in the header and the business list, which load with the page.
      window.location.reload();
    } catch (error) {
      setProblem(fail(error));
      setBusy(false);
    }
  }

  return (
    <Section
      title="Business"
      note={`Your role here: ${report.my_role}. ${report.can_rename ? "" : "Only owners and admins can rename the business."}`}
    >
      <form onSubmit={save} className="flex flex-wrap items-end gap-3">
        <label className="w-full max-w-sm text-sm">
          <span className="mb-1 block text-xs text-muted">Business name</span>
          <input
            value={name}
            required
            minLength={2}
            maxLength={100}
            disabled={!report.can_rename}
            onChange={(event) => setName(event.target.value)}
            className={`${field} disabled:opacity-60`}
          />
        </label>
        {report.can_rename && (
          <button
            type="submit"
            disabled={busy || !changed || name.trim().length < 2}
            className={primary}
          >
            {busy ? "Saving…" : "Rename"}
          </button>
        )}
      </form>
      {problem && <Alert>{problem}</Alert>}
    </Section>
  );
}

function Members({
  report,
  onChanged,
  onReload,
  fail,
}: {
  report: MembersReport;
  onChanged: (report: MembersReport) => void;
  onReload: () => void;
  fail: (error: unknown) => string;
}) {
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("viewer");
  const [busy, setBusy] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const base = `/api/v1/organizations/${report.organization.id}/members`;
  const options = givable(report.my_role);

  async function run(
    key: string,
    request: () => Promise<Response>,
    done: string,
  ) {
    setBusy(key);
    setProblem(null);
    setNotice(null);
    try {
      const response = await request();
      if (response.status === 204) onReload();
      else
        onChanged({
          ...report,
          members: ((await response.json()) as { members: Member[] }).members,
        });
      setNotice(done);
      return true;
    } catch (error) {
      setProblem(fail(error));
      return false;
    } finally {
      setBusy(null);
      setConfirming(null);
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    const ok = await run(
      "add",
      () =>
        callApi(base, {
          method: "POST",
          body: JSON.stringify({ email: email.trim(), role }),
        }),
      `${email.trim()} was added as ${role}.`,
    );
    if (ok) setEmail("");
  }

  async function leave(member: Member) {
    const ok = await run(
      "leave",
      () => callApi(`${base}/${member.user_id}`, { method: "DELETE" }),
      "You left.",
    );
    // The business is no longer yours; reloading picks your next one (or offers to create one).
    if (ok) window.location.reload();
  }

  /** Whether this user may change or remove a member, by the database's rules. */
  function canTouch(member: Member) {
    if (!report.can_manage || member.user_id === report.me) return false;
    return (
      report.my_role === "owner" || ["analyst", "viewer"].includes(member.role)
    );
  }

  return (
    <Section
      title="Members"
      note="Who can see this business, and what each person can do. Owners and admins manage members; only owners can give or change the owner and admin roles. A business always keeps at least one owner."
    >
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead className="text-xs text-muted">
            <tr>
              <th className="pb-2 font-medium">Person</th>
              <th className="pb-2 pl-3 font-medium">Role</th>
              <th className="pb-2 pl-3 font-medium">Joined</th>
              <th className="pb-2 pl-3" />
            </tr>
          </thead>
          <tbody>
            {report.members.map((m) => {
              const mine = m.user_id === report.me;
              return (
                <tr
                  key={m.user_id}
                  className="border-t border-line align-middle"
                >
                  <td className="py-2.5 pr-3">
                    <span className="font-medium">
                      {m.full_name ?? "No name yet"}
                    </span>
                    {mine && (
                      <span className="ml-2 text-xs text-muted">(you)</span>
                    )}
                    <span className="block text-xs text-muted">
                      {m.email ?? "No email"}
                    </span>
                  </td>
                  <td className="py-2.5 pl-3">
                    {canTouch(m) ? (
                      <select
                        aria-label={`Role of ${m.full_name ?? m.email}`}
                        value={m.role}
                        disabled={busy !== null}
                        onChange={(event) =>
                          run(
                            `role-${m.user_id}`,
                            () =>
                              callApi(`${base}/${m.user_id}`, {
                                method: "PATCH",
                                body: JSON.stringify({
                                  role: event.target.value,
                                }),
                              }),
                            `${m.full_name ?? m.email} is now ${event.target.value}.`,
                          )
                        }
                        className="rounded-full border border-line bg-white px-3 py-1.5"
                      >
                        {ROLES.filter(
                          (r) => options.includes(r.id) || r.id === m.role,
                        ).map((r) => (
                          <option
                            key={r.id}
                            value={r.id}
                            disabled={!options.includes(r.id)}
                          >
                            {r.label}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <span className="capitalize">{m.role}</span>
                    )}
                  </td>
                  <td className="py-2.5 pl-3 whitespace-nowrap text-muted">
                    {new Date(m.joined_at).toLocaleDateString("en-IN", {
                      timeZone: "Asia/Kolkata",
                      day: "numeric",
                      month: "short",
                      year: "numeric",
                    })}
                  </td>
                  <td className="py-2.5 pl-3 text-right">
                    {(canTouch(m) || mine) &&
                      (confirming === m.user_id ? (
                        <span className="inline-flex items-center gap-2">
                          <span className="text-xs text-muted">
                            {mine ? "Leave this business?" : "Remove?"}
                          </span>
                          <button
                            type="button"
                            disabled={busy !== null}
                            onClick={() =>
                              mine
                                ? leave(m)
                                : run(
                                    `remove-${m.user_id}`,
                                    () =>
                                      callApi(`${base}/${m.user_id}`, {
                                        method: "DELETE",
                                      }),
                                    `${m.full_name ?? m.email} was removed.`,
                                  )
                            }
                            className="rounded-full bg-rust px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                          >
                            Yes
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirming(null)}
                            className={secondary}
                          >
                            No
                          </button>
                        </span>
                      ) : (
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() => setConfirming(m.user_id)}
                          className={secondary}
                        >
                          {mine ? "Leave" : "Remove"}
                        </button>
                      ))}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {report.can_manage && (
        <form onSubmit={add} className="space-y-2 rounded-2xl bg-canvas p-4">
          <p className="text-sm font-semibold">Add a member</p>
          <div className="flex flex-wrap items-end gap-3">
            <label className="w-full max-w-xs text-sm">
              <span className="mb-1 block text-xs text-muted">Their email</span>
              <input
                type="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="name@example.com"
                className={field.replace("bg-canvas", "bg-white")}
              />
            </label>
            <label className="text-sm">
              <span className="mb-1 block text-xs text-muted">Role</span>
              <select
                value={role}
                onChange={(event) => setRole(event.target.value as Role)}
                className="rounded-full border border-line bg-white px-4 py-2.5"
              >
                {ROLES.filter((r) => options.includes(r.id)).map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.label}
                  </option>
                ))}
              </select>
            </label>
            <button type="submit" disabled={busy !== null} className={primary}>
              {busy === "add" ? "Adding…" : "Add"}
            </button>
          </div>
          <p className="text-xs text-muted">
            They need a DataKart account first: ask them to sign up, then add
            them here. DataKart does not send invitation emails.
          </p>
        </form>
      )}
      {notice && (
        <p role="status" className="text-sm text-teal">
          {notice}
        </p>
      )}
      {problem && <Alert>{problem}</Alert>}
      <dl className="grid gap-x-6 gap-y-1 text-xs text-muted sm:grid-cols-2">
        {ROLES.map((r) => (
          <div key={r.id}>
            <dt className="inline font-semibold">{r.label}: </dt>
            <dd className="inline">{r.what}</dd>
          </div>
        ))}
      </dl>
    </Section>
  );
}
