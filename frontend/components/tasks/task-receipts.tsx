"use client";

import { useQuery } from "@tanstack/react-query";
import { ApiError, request, taskReceiptUrl } from "@/lib/api/client";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { formatMoney } from "@/lib/format";

type Receipt = {
  id: string;
  decision: "attached" | "deferred";
  materials_cost: string;
  created_at: string;
  actor_name: string;
  file_name: string | null;
};
type ReceiptInfo = {
  status: "attached" | "deferred" | "missing" | "not_required";
  items: Receipt[];
};
const labels = {
  attached: "Receipt attached",
  deferred: "Technician chose to add receipt later",
  missing: "Receipt not attached",
  not_required: "No materials receipt required",
};

export function TaskReceipts({ taskId }: { taskId: string }) {
  const report = useQuery({
    queryKey: ["task-receipts", taskId],
    queryFn: () =>
      request<ReceiptInfo>(`/tasks/${encodeURIComponent(taskId)}/receipts`),
    retry: false,
  });
  if (report.error instanceof ApiError && [404,503].includes(report.error.status)) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Materials receipts</CardTitle>
      </CardHeader>
      <CardBody className="space-y-3">
        {report.isPending ? (
          <p className="text-sm text-ink-muted">Loading receipts…</p>
        ) : report.isError ? (
          <div role="status" className="text-sm text-ink-muted">
            {report.error instanceof ApiError &&
            [404, 503].includes(report.error.status)
              ? "Receipts are not enabled on this backend yet."
              : "Could not load receipts."}
            <button
              type="button"
              onClick={() => void report.refetch()}
              className="ml-2 underline"
            >
              Retry
            </button>
          </div>
        ) : (
          report.data && (
            <>
              <p className="text-sm font-medium">
                {labels[report.data.status]}
              </p>
              <div className="divide-y divide-line">
                {report.data.items.map((item) => (
                  <div
                    key={item.id}
                    className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm"
                  >
                    <div>
                      <p>
                        {item.decision === "deferred"
                          ? "Add later — explicitly selected by technician"
                          : item.file_name}
                      </p>
                      <p className="mt-1 text-xs text-ink-muted">
                        {item.actor_name} ·{" "}
                        {new Date(item.created_at).toLocaleString()} · materials{" "}
                        {formatMoney(item.materials_cost)}
                      </p>
                    </div>
                    {item.decision === "attached" && (
                      <a
                        href={taskReceiptUrl(taskId, item.id)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="font-medium underline"
                      >
                        Open receipt
                      </a>
                    )}
                  </div>
                ))}
              </div>
            </>
          )
        )}
      </CardBody>
    </Card>
  );
}
