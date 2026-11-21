"use client";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { request } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import type { Customer } from "@/lib/types";
export function SaveCustomer({ customer }: { customer: Customer | null }) {
  const cache = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (!customer || customer.is_saved !== false) return null;
  return (
    <div className="rounded-md border border-line bg-surface p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>
          One-off customer{" "}
          <span aria-hidden="true" className="mx-1 text-ink-muted">
            &middot;
          </span>{" "}
          {customer.full_name}
        </span>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            setError("");
            try {
              await request(`/customers/${customer.id}/save`, {
                method: "POST",
              });
              await Promise.all([
                cache.invalidateQueries({ queryKey: ["tasks"] }),
                cache.invalidateQueries({ queryKey: ["task"] }),
                cache.invalidateQueries({ queryKey: ["customers"] }),
              ]);
            } catch (e) {
              setError(
                e instanceof Error ? e.message : "Could not save customer",
              );
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? "Saving…" : "+ Save customer"}
        </Button>
      </div>
      {error && (
        <p role="alert" className="mt-2 text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
