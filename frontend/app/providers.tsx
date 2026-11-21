"use client";

import {
  QueryClient,
  QueryClientProvider,
  useIsMutating,
} from "@tanstack/react-query";
import { useState } from "react";

function SavingIndicator() {
  const pending = useIsMutating();
  return pending > 0 ? (
    <div
      role="status"
      className="fixed right-5 top-4 z-[100] flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-2 text-xs text-brand shadow-sm"
    >
      <span className="size-3 animate-spin rounded-full border-2 border-brand/30 border-t-brand motion-reduce:animate-none" />
      Saving changes…
    </div>
  ) : null;
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 10_000,
            refetchOnWindowFocus: false,
            retry: false,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={client}>
      <SavingIndicator />
      {children}
    </QueryClientProvider>
  );
}
