"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgePercent } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { FoodImage } from "@/components/food/bits";
import { Modal } from "@/components/ui/dialog";
import { Button, ButtonLink } from "@/components/ui/button";
import { Badge, EmptyState, ErrorState, Skeleton } from "@/components/ui/primitives";
import { api, errorMessage } from "@/lib/api";
import { dateLabel, rupees, timeLabel } from "@/lib/format";
import type { Reservation } from "@/lib/types";
import { invalidateAfterReservation } from "./reserve-modal";

export const reservationsKey = ["last-call", "reservations"] as const;

export function useReservations() {
  return useQuery({ queryKey: reservationsKey, queryFn: () => api.get<{ reservations: Reservation[] }>("/api/last-call/reservations").then((r) => r.reservations) });
}

const STATUS_TONE = { reserved: "success", collected: "neutral", cancelled: "danger" } as const;
const STATUS_LABEL = { reserved: "Reserved", collected: "Collected", cancelled: "Cancelled" } as const;

export function ReservationList({ limit, emptyCta = true }: { limit?: number; emptyCta?: boolean }) {
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useReservations();
  const [cancelling, setCancelling] = useState<Reservation | null>(null);

  const cancel = useMutation({
    mutationFn: (id: string) => api.post<{ refund_note: string | null }>(`/api/last-call/reservations/${id}/cancel`),
    onSuccess: (r) => {
      toast.success("Reservation cancelled", { description: r.refund_note ?? "The portion is back for other students." });
      invalidateAfterReservation(qc);
      setCancelling(null);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  if (isLoading)
    return (
      <div className="space-y-3">
        {[0, 1].map((i) => (
          <Skeleton key={i} className="h-24 rounded-[20px]" />
        ))}
      </div>
    );
  if (error) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
  const rows = limit ? (data ?? []).slice(0, limit) : data ?? [];
  if (!rows.length)
    return (
      <EmptyState
        icon={<BadgePercent className="size-6" />}
        title="No reservations yet"
        description="Reserve a discounted surplus portion and it will show up here with its pickup code."
        action={emptyCta ? <ButtonLink href="/last-call">Browse Last Call</ButtonLink> : undefined}
      />
    );

  return (
    <>
      <ul className="space-y-3">
        {rows.map((r) => (
          <li key={r.id} className="flex flex-col gap-3 rounded-[20px] border border-sand-200 bg-white p-3 shadow-soft sm:flex-row sm:items-center">
            <div className="flex min-w-0 flex-1 items-center gap-3">
              <FoodImage src={r.listing.image_url} alt={r.listing.title} className="size-16 shrink-0 rounded-2xl" sizes="64px" />
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-1.5">
                  <p className="truncate font-bold">
                    {r.quantity} × {r.listing.title}
                  </p>
                  <Badge tone={STATUS_TONE[r.status]}>{STATUS_LABEL[r.status]}</Badge>
                  {r.is_demo && <Badge>Demo</Badge>}
                </div>
                <p className="truncate text-xs text-ink-500">
                  {r.listing.restaurant} · {r.listing.area} · {dateLabel(r.listing.collect_from)}, {timeLabel(r.listing.collect_from)} – {timeLabel(r.listing.collect_until)}
                </p>
                <p className="text-xs text-ink-600">
                  <span className="font-semibold tabular">{rupees(r.total)}</span> · saved <span className="tabular">{rupees(r.savings)}</span>
                </p>
              </div>
            </div>
            <div className="flex items-center gap-3 sm:shrink-0">
              {r.status === "reserved" && (
                <>
                  <span className="rounded-xl border border-dashed border-brand-300 bg-brand-50 px-3 py-1.5 font-display text-sm font-bold tracking-wider tabular" aria-label={`Pickup code ${r.pickup_code}`}>
                    {r.pickup_code}
                  </span>
                  <Button size="sm" variant="ghost" onClick={() => setCancelling(r)}>
                    Cancel
                  </Button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
      <Modal open={!!cancelling} onOpenChange={(o) => !o && setCancelling(null)} title="Cancel this reservation?" description={cancelling ? `${cancelling.quantity} × ${cancelling.listing.title}` : undefined} size="sm">
        <div className="space-y-4 p-6">
          <p className="text-sm text-ink-600">The portion goes back to other students. If you logged it in Pocket, that expense is removed too.</p>
          <div className="flex gap-2">
            <Button variant="outline" className="flex-1" onClick={() => setCancelling(null)}>
              Keep it
            </Button>
            <Button variant="danger" className="flex-1" loading={cancel.isPending} onClick={() => cancelling && cancel.mutate(cancelling.id)}>
              Cancel reservation
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
