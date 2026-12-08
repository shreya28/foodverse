"use client";

import { MotionConfig } from "framer-motion";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { Toaster } from "sonner";
import { ApiError } from "@/lib/api";
import { DemoClockProvider } from "@/lib/demo-clock";

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000,
            refetchOnWindowFocus: false,
            retry: (count, err) => !(err instanceof ApiError && err.status > 0 && err.status < 500) && count < 1,
          },
        },
      }),
  );
  return (
    <QueryClientProvider client={client}>
      <DemoClockProvider>
        <MotionConfig reducedMotion="user">{children}</MotionConfig>
      </DemoClockProvider>
      <Toaster
        position="top-center"
        offset={72}
        toastOptions={{
          classNames: {
            toast: "!rounded-2xl !border !border-sand-200 !bg-white !shadow-lift !font-sans !text-ink-900",
            description: "!text-ink-500",
            actionButton: "!bg-brand-500 !text-white !rounded-full",
          },
        }}
      />
    </QueryClientProvider>
  );
}
