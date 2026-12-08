"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, errorMessage } from "./api";
import { useDemoClock } from "./demo-clock";
import type { Dashboard, DataSource, DiscoverContext, FoodItem, User } from "./types";

export const keys = {
  me: ["me"] as const,
  meta: ["meta"] as const,
  dashboard: (at: string | null) => ["dashboard", at] as const,
  context: (at: string | null) => ["context", at] as const,
  item: (id: string, at: string | null) => ["item", id, at] as const,
};

export function useMe() {
  return useQuery({ queryKey: keys.me, queryFn: () => api.get<{ user: User }>("/api/auth/me").then((r) => r.user), staleTime: 60_000, retry: false });
}

export function useMeta() {
  return useQuery({
    queryKey: keys.meta,
    queryFn: () => api.get<{ data_source: DataSource; ai: { enabled: boolean; provider: string; notice: string | null }; payments: { enabled: boolean; mode: "test" | "off" }; concept_notice: string }>("/api/meta"),
    staleTime: Infinity,
  });
}

export function useDashboard() {
  const { at } = useDemoClock();
  return useQuery({ queryKey: keys.dashboard(at), queryFn: () => api.get<Dashboard>("/api/dashboard", { at }) });
}

export function useDiscoverContext() {
  const { at } = useDemoClock();
  return useQuery({ queryKey: keys.context(at), queryFn: () => api.get<DiscoverContext>("/api/discover/context", { at }), refetchInterval: at ? false : 60_000 });
}

export function useItem(id: string | null) {
  const { at } = useDemoClock();
  return useQuery({ queryKey: keys.item(id ?? "", at), queryFn: () => api.get<{ item: FoodItem }>(`/api/items/${id}`, { at }).then((r) => r.item), enabled: !!id });
}

/** Save / unsave a dish. Updates every cached list optimistically by refetching. */
export function useToggleSave() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, saved }: { id: string; saved: boolean }) => (saved ? api.del(`/api/items/${id}/save`) : api.post(`/api/items/${id}/save`)),
    onSuccess: (_d, v) => {
      toast.success(v.saved ? "Removed from saved" : "Saved to your favourites", { description: v.saved ? undefined : "Food DNA will learn from this." });
      qc.invalidateQueries({ predicate: (q) => ["dashboard", "discover", "item", "saved", "food-dna-insights"].includes(String(q.queryKey[0])) });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
}

/** True when bookings and reservations go through Razorpay test-mode checkout. */
export function usePaymentsEnabled(): boolean {
  return useMeta().data?.payments?.enabled ?? false;
}
