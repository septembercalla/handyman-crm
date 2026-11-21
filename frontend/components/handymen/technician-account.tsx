"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { request } from "@/lib/api/client";
import { Card, CardHeader, CardTitle, CardBody } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/common/field";

type Account = {
  has_account: boolean;
  email: string | null;
  is_active: boolean | null;
};
export function TechnicianAccount({
  handymanId,
  email: initialEmail,
  isAdmin,
}: {
  handymanId: string;
  email: string;
  isAdmin: boolean;
}) {
  const [email, setEmail] = useState(initialEmail);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const account = useQuery({
    queryKey: ["technician-account", handymanId],
    queryFn: () => request<Account>(`/handymen/${handymanId}/account`),
    enabled: isAdmin,
    retry: false,
  });
  async function create() {
    setBusy(true);
    setError("");
    try {
      await request(`/handymen/${handymanId}/account`, {
        method: "POST",
        body: { email, password },
      });
      setPassword("");
      await account.refetch();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create account");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>App access</CardTitle>
      </CardHeader>
      <CardBody className="space-y-3">
        {!isAdmin ? (
          <p className="text-sm text-ink-muted">
            A worker profile is not a sign-in account. Ask an administrator to
            create app access here.
          </p>
        ) : account.isPending ? (
          <p>Loading account…</p>
        ) : account.isError ? (
          <p role="alert" className="text-sm text-danger">
            Could not load app access. The backend may need updating.
            <button
              className="ml-2 underline"
              onClick={() => void account.refetch()}
            >
              Retry
            </button>
          </p>
        ) : account.data?.has_account ? (
          <>
            <p className="font-medium">{account.data.email}</p>
            <p className="text-xs text-ink-muted">
              {account.data.is_active
                ? "Ready to sign in to NOVAfix using this email and the assigned password."
                : "Account disabled"}
            </p>
          </>
        ) : (
          <>
            <p className="text-xs text-ink-muted">
              Create the worker’s sign-in for the mobile app. Their team profile
              and payout percentage stay unchanged.
            </p>
            <Field label="Sign-in email">
              <Input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </Field>
            <Field
              label="Initial password"
              hint="At least 12 characters. Give these credentials to the worker."
            >
              <Input
                type="password"
                autoComplete="new-password"
                minLength={12}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </Field>
            {error && (
              <p role="alert" className="text-sm text-danger">
                {error}
              </p>
            )}
            <Button
              type="button"
              disabled={busy || !email || password.length < 12}
              onClick={() => void create()}
            >
              {busy ? "Creating…" : "Create app account"}
            </Button>
          </>
        )}
      </CardBody>
    </Card>
  );
}
