"use client";
import { useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { request } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTrigger } from "@/components/ui/dialog";
import type { Lead } from "@/lib/api/operations";
export function DeleteLead({ lead }: { lead: Lead }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const cache = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  async function remove() {
    setBusy(true);
    setError("");
    try {
      await request(`/leads/${lead.id}`, { method: "DELETE" });
      setOpen(false);
      if (pathname === `/leads/${lead.id}`) router.replace("/leads");
      void cache.invalidateQueries({ queryKey: ["leads"] });
      void cache.invalidateQueries({ queryKey: ["operations"] });
      toast.success("Lead deleted");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete lead");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog
      open={open}
      onOpenChange={(value) => {
        if (!busy) setOpen(value);
      }}
    >
      <DialogTrigger asChild>
        <Button size="sm" variant="dangerOutline">
          Delete
        </Button>
      </DialogTrigger>
      <DialogContent title="Permanently delete lead?" description={lead.name}>
        <div className="space-y-4 p-4">
          <p className="text-sm">
            This removes this lead, its notes, activity history and original
            photos. This cannot be undone.
          </p>
          {lead.converted_task_id && (
            <p className="text-sm">
              The booked job and its copied photos will remain.
            </p>
          )}
          {error && (
            <p role="alert" className="text-sm text-danger">
              {error}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => setOpen(false)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={busy}
              onClick={() => void remove()}
            >
              {busy ? "Deleting…" : "Delete permanently"}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
