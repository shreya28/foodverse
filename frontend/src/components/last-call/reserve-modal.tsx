"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { CheckCircle2, Info, Minus, Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { DietMark, FoodImage } from "@/components/food/bits";
import { Modal } from "@/components/ui/dialog";
import { Button, ButtonLink } from "@/components/ui/button";
import { Badge, Skeleton } from "@/components/ui/primitives";
import { api, errorMessage } from "@/lib/api";
import { usePaymentsEnabled } from "@/lib/queries";
import { type Checkout, payWithRazorpay } from "@/lib/razorpay";
import { rupees, timeLabel } from "@/lib/format";
import type { Listing, Reservation } from "@/lib/types";

const PER_USER_CAP = 3;

export function invalidateAfterReservation(qc: ReturnType<typeof useQueryClient>) {
  qc.invalidateQueries({ predicate: (q) => ["last-call", "dashboard", "pocket", "orders"].includes(String(q.queryKey[0])) });
}

export function ReserveModal({ listing, onClose }: { listing: Listing | null; onClose: () => void }) {
  return (
    <Modal open={!!listing} onOpenChange={(o) => !o && onClose()} title={listing ? `Reserve ${listing.title}` : "Reserve"} description={listing ? `${listing.restaurant.name} · ${listing.restaurant.area}` : undefined} size="md">
      {/* keyed so state resets per listing */}
      {listing && <ReserveBody key={listing.id} listing={listing} onClose={onClose} />}
    </Modal>
  );
}

function ReserveBody({ listing, onClose }: { listing: Listing; onClose: () => void }) {
  const qc = useQueryClient();
  const [qty, setQty] = useState(1);
  const [logExpense, setLogExpense] = useState(true);
  const [done, setDone] = useState<Reservation | null>(null);
  const paymentsOn = usePaymentsEnabled();

  const detail = useQuery({
    queryKey: ["last-call", "listing", listing.id],
    queryFn: () => api.get<{ listing: Listing }>(`/api/last-call/listings/${listing.id}`).then((r) => r.listing),
  });
  const l = detail.data ?? listing;
  const mine = l.my_reserved ?? 0;
  const max = Math.max(0, Math.min(l.remaining, PER_USER_CAP - mine, 3));

  const reserve = useMutation({
    mutationFn: async (): Promise<Reservation | null> => {
      const r = await api.post<{ reservation: Reservation; payment: Checkout | null }>(`/api/last-call/listings/${listing.id}/reserve`, { quantity: qty, log_expense: logExpense });
      if (!r.payment) return r.reservation;
      const paid = await payWithRazorpay(r.payment);
      return paid.status === "confirmed" ? { ...r.reservation, status: "reserved" } : null;
    },
    onSuccess: (r) => {
      invalidateAfterReservation(qc);
      if (!r) {
        toast("Payment cancelled", { description: "Nothing was reserved, and the portions are back for others." });
        return;
      }
      setDone(r);
      toast.success(paymentsOn ? "Paid (test) and reserved" : "Demo reservation confirmed", { description: `Pickup code ${r.pickup_code}` });
    },
    onError: () => invalidateAfterReservation(qc),
  });

  if (done) {
    return (
      <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, ease: "easeOut" }} className="space-y-5 p-6 text-center">
        <span className="mx-auto grid size-14 place-items-center rounded-full bg-success-50 text-success-600">
          <CheckCircle2 className="size-7" />
        </span>
        <div>
          <h3 className="font-display text-xl font-bold">You&apos;re on the list</h3>
          <p className="mt-1 text-sm text-ink-500">
            {done.quantity} × {done.listing.title} at {done.listing.restaurant}
          </p>
        </div>
        <div className="rounded-2xl border border-dashed border-brand-300 bg-brand-50 px-4 py-4">
          <p className="text-2xs font-semibold uppercase tracking-wider text-brand-700">Pickup code</p>
          <p className="font-display text-3xl font-extrabold tracking-widest tabular">{done.pickup_code}</p>
          <p className="mt-1 text-xs text-ink-600">
            Collect {timeLabel(done.listing.collect_from)} – {timeLabel(done.listing.collect_until)} · {done.listing.area}
          </p>
        </div>
        <div className="grid grid-cols-2 gap-2 text-sm">
          <div className="rounded-xl bg-sand-50 p-3">
            <p className="text-xs text-ink-500">{paymentsOn ? "Paid (test mode)" : "You pay at pickup"}</p>
            <p className="font-bold tabular">{rupees(done.total)}</p>
          </div>
          <div className="rounded-xl bg-success-50 p-3">
            <p className="text-xs text-success-700">You save</p>
            <p className="font-bold text-success-700 tabular">{rupees(done.savings)}</p>
          </div>
        </div>
        <p role="note" className="rounded-xl bg-warning-50 px-3 py-2 text-xs font-medium text-warning-600">
          Demo reservation: no real food is held and no restaurant is notified.
        </p>
        <div className="flex gap-2">
          <Button variant="outline" className="flex-1" onClick={onClose}>
            Done
          </Button>
          <ButtonLink href="/orders" className="flex-1" onClick={onClose}>
            View my plans
          </ButtonLink>
        </div>
      </motion.div>
    );
  }

  return (
    <div className="space-y-5 p-6">
      <div className="flex gap-3">
        <FoodImage src={l.image_url} alt={l.title} className="size-20 shrink-0 rounded-2xl" sizes="80px" />
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <DietMark diet={l.diet} />
            <p className="truncate font-bold">{l.title}</p>
          </div>
          <p className="mt-1 text-sm">
            <span className="font-bold tabular">{rupees(l.discounted_price)}</span> <span className="text-ink-400 line-through tabular">{rupees(l.original_price)}</span>{" "}
            <Badge tone="brand">{l.discount_pct}% off</Badge>
          </p>
          <p className="mt-1 text-xs text-ink-500">
            Pickup {timeLabel(l.collect_from)} – {timeLabel(l.collect_until)} · {l.remaining} left
          </p>
        </div>
      </div>

      {detail.isLoading ? (
        <Skeleton className="h-4 w-1/2" />
      ) : (
        l.nutrition && (
          <p className="text-xs text-ink-500">
            ~{Math.round(l.nutrition.calories)} kcal · {l.nutrition.protein_g} g protein ({l.nutrition.source_type === "verified" ? "verified" : "estimate"})
            {l.nutrition.allergens.length > 0 && <> · Contains {l.nutrition.allergens.join(", ")}</>}
          </p>
        )
      )}

      <div className="flex items-center justify-between rounded-2xl border border-sand-200 p-3">
        <div>
          <p className="text-sm font-semibold">Portions</p>
          <p className="text-xs text-ink-500">{mine > 0 ? `You already hold ${mine}. ` : ""}Up to {PER_USER_CAP} per student, so more people get a share.</p>
        </div>
        <div className="flex items-center gap-2" role="group" aria-label="Quantity">
          <Button size="icon-sm" variant="outline" onClick={() => setQty((q) => Math.max(1, q - 1))} disabled={qty <= 1} aria-label="Fewer portions">
            <Minus className="size-3.5" />
          </Button>
          <span className="w-6 text-center font-display text-lg font-bold tabular" aria-live="polite">
            {qty}
          </span>
          <Button size="icon-sm" variant="outline" onClick={() => setQty((q) => Math.min(max, q + 1))} disabled={qty >= max} aria-label="More portions">
            <Plus className="size-3.5" />
          </Button>
        </div>
      </div>

      <label className="flex cursor-pointer items-start gap-3 text-sm">
        <input type="checkbox" checked={logExpense} onChange={(e) => setLogExpense(e.target.checked)} className="mt-0.5 size-4 accent-brand-500" />
        <span>
          <span className="font-semibold">Log {rupees(l.discounted_price * qty)} in Pocket</span>
          <span className="block text-xs text-ink-500">Keeps your food budget accurate.</span>
        </span>
      </label>

      {max === 0 && <p className="rounded-xl bg-sand-100 px-3 py-2 text-sm text-ink-700">You can&apos;t reserve more of this deal right now.</p>}
      {reserve.error && (
        <p role="alert" className="rounded-xl bg-danger-50 px-3 py-2 text-sm font-medium text-danger-600">
          {errorMessage(reserve.error)}
        </p>
      )}

      <p className="flex items-start gap-1.5 text-xs text-ink-500">
        <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
        {paymentsOn
          ? "Demo flow: you pay through Razorpay in test mode (use a test card or UPI). No real money moves and no real food is reserved."
          : "Demo flow: no real food is reserved and nothing is paid. You would pay at pickup."}
      </p>

      <Button size="lg" className="w-full" onClick={() => reserve.mutate()} loading={reserve.isPending} disabled={max === 0}>
        {paymentsOn ? "Pay (test) & reserve" : "Confirm reservation"} · {rupees(l.discounted_price * qty)}
      </Button>
    </div>
  );
}
