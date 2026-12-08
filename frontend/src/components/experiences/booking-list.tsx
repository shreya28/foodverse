"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PartyPopper } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { FoodImage } from "@/components/food/bits";
import { Modal } from "@/components/ui/dialog";
import { Button, ButtonLink } from "@/components/ui/button";
import { Badge, EmptyState, ErrorState, Skeleton } from "@/components/ui/primitives";
import { api, errorMessage } from "@/lib/api";
import { dateLabel, hhmmTo12, rupees } from "@/lib/format";
import type { Booking } from "@/lib/types";
import { OCCASION_LABELS } from "./shared";

export function BookingList() {
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["experiences", "bookings"],
    queryFn: () => api.get<{ bookings: Booking[] }>("/api/experiences/bookings").then((r) => r.bookings),
  });
  const [cancelling, setCancelling] = useState<Booking | null>(null);
  const cancel = useMutation({
    mutationFn: (id: string) => api.post<{ refund_note: string | null }>(`/api/experiences/bookings/${id}/cancel`),
    onSuccess: (r) => {
      toast.success("Booking cancelled", r.refund_note ? { description: r.refund_note } : undefined);
      qc.invalidateQueries({ predicate: (q) => ["experiences", "orders", "pocket", "dashboard"].includes(String(q.queryKey[0])) });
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
  if (!data?.length)
    return (
      <EmptyState
        icon={<PartyPopper className="size-6" />}
        title="No plans booked yet"
        description="Group dinners, birthday tables and food trails near campus, priced per person."
        action={<ButtonLink href="/experiences">Find an experience</ButtonLink>}
      />
    );

  return (
    <>
      <ul className="space-y-3">
        {data.map((b) => (
          <li key={b.id} className="flex flex-col gap-3 rounded-[20px] border border-sand-200 bg-white p-3 shadow-soft sm:flex-row sm:items-center">
            <Link href={`/experiences/${b.experience.slug}`} className="flex min-w-0 flex-1 items-center gap-3 rounded-2xl">
              <FoodImage src={b.experience.image_url} alt={b.experience.title} className="size-16 shrink-0 rounded-2xl" sizes="64px" />
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-1.5">
                  <p className="truncate font-bold">{b.experience.title}</p>
                  <Badge tone={b.status === "confirmed" ? "success" : "danger"}>{b.status === "confirmed" ? "Confirmed" : "Cancelled"}</Badge>
                  {b.is_demo && <Badge>Demo</Badge>}
                </div>
                <p className="truncate text-xs text-ink-500">
                  {dateLabel(b.booking_date, { weekday: "short", day: "numeric", month: "short" })} · {hhmmTo12(b.time_slot)} · {b.group_size} people
                  {b.occasion ? ` · ${OCCASION_LABELS[b.occasion] ?? b.occasion}` : ""}
                </p>
                <p className="text-xs text-ink-600">
                  {b.experience.venue_name}, {b.experience.area} · <span className="font-semibold tabular">{rupees(b.total)}</span>
                </p>
              </div>
            </Link>
            <div className="flex items-center gap-3 sm:shrink-0">
              <span className="font-display text-sm font-bold tracking-wider text-ink-700" aria-label={`Reference ${b.reference}`}>
                {b.reference}
              </span>
              {b.status === "confirmed" && (
                <Button size="sm" variant="ghost" onClick={() => setCancelling(b)}>
                  Cancel
                </Button>
              )}
            </div>
          </li>
        ))}
      </ul>
      <Modal open={!!cancelling} onOpenChange={(o) => !o && setCancelling(null)} title="Cancel this booking?" description={cancelling?.experience.title} size="sm">
        <div className="space-y-4 p-6">
          <p className="text-sm text-ink-600">This is a demo booking, so no venue is notified. If you logged your share in Pocket, that expense is removed too.</p>
          <div className="flex gap-2">
            <Button variant="outline" className="flex-1" onClick={() => setCancelling(null)}>
              Keep booking
            </Button>
            <Button variant="danger" className="flex-1" loading={cancel.isPending} onClick={() => cancelling && cancel.mutate(cancelling.id)}>
              Cancel booking
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
