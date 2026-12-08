"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, ThumbsDown, ThumbsUp } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { AvailabilityPill, DietMark, FoodImage, MatchRing } from "@/components/food/bits";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { Badge } from "@/components/ui/primitives";
import { api, errorMessage } from "@/lib/api";
import { useDemoClock } from "@/lib/demo-clock";
import { cn, rupees } from "@/lib/format";
import type { FoodItem, PocketSnapshot } from "@/lib/types";

/** A recommendation inside the chat: compact, explainable, actionable. */
export function RecCard({ item, rank, onOpen, onChanged }: { item: FoodItem; rank: number; onOpen: (id: string) => void; onChanged: () => void }) {
  const qc = useQueryClient();
  const { at } = useDemoClock();
  const [vote, setVote] = useState(item.feedback ?? null);
  const [confirm, setConfirm] = useState(false);
  const [logExpense, setLogExpense] = useState(true);
  const rid = item.recommendation_id;
  const price = item.match?.effective_price ?? item.price;

  const feedback = useMutation({
    mutationFn: (v: "up" | "down") => api.post(`/api/crave/recommendations/${rid}/feedback`, { vote: v }),
    onMutate: (v) => setVote(v),
    onSuccess: (_d, v) => {
      toast.success(v === "up" ? "Noted. More like this." : "Got it. Fewer like this.", { description: "Food DNA learns from your feedback." });
      onChanged();
    },
    onError: (e) => {
      setVote(item.feedback ?? null);
      toast.error(errorMessage(e));
    },
  });

  const choose = useMutation({
    mutationFn: () => api.post<{ amount: number; expense_id: string | null; pocket: PocketSnapshot }>(`/api/crave/recommendations/${rid}/select`, { log_expense: logExpense, at }),
    onSuccess: (r) => {
      setVote("chosen");
      setConfirm(false);
      toast.success(`${item.name} it is`, {
        description: r.expense_id
          ? `Logged ${rupees(r.amount)} in Pocket.${r.pocket.remaining_today != null ? ` ${rupees(Math.max(0, r.pocket.remaining_today))} left for today.` : ""}`
          : "Saved as your choice. Not logged in Pocket.",
      });
      qc.invalidateQueries({ predicate: (q) => ["dashboard", "pocket", "food-dna-insights"].includes(String(q.queryKey[0])) });
      onChanged();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <article className={cn("flex gap-3 rounded-2xl border bg-white p-3 shadow-soft transition-shadow hover:shadow-lift", vote === "chosen" ? "border-success-600/40 ring-1 ring-success-600/30" : "border-sand-200")}>
      <button type="button" onClick={() => onOpen(item.id)} className="relative shrink-0 overflow-hidden rounded-xl" aria-label={`View details for ${item.name}`}>
        <FoodImage src={item.image_url} alt={item.name} className="size-24 sm:size-28" sizes="112px" />
        <span className="absolute left-1.5 top-1.5 grid size-6 place-items-center rounded-full bg-white/95 text-2xs font-bold shadow-soft">{rank}</span>
      </button>
      <div className="min-w-0 flex-1">
        <div className="flex items-start gap-2">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1.5">
              <DietMark diet={item.diet} />
              <button type="button" onClick={() => onOpen(item.id)} className="truncate text-left text-[15px] font-bold hover:underline">
                {item.name}
              </button>
            </div>
            <p className="truncate text-xs text-ink-500">
              {item.restaurant.name} · {item.restaurant.distance_km} km · {item.prep_minutes} min
            </p>
          </div>
          {item.match?.percent != null && <MatchRing percent={item.match.percent} size={38} />}
        </div>
        <ul className="mt-1.5 space-y-0.5 text-xs text-ink-600">
          {item.match?.reasons.slice(0, 2).map((r) => (
            <li key={r} className="flex gap-1.5">
              <Check className="mt-0.5 size-3 shrink-0 text-success-600" aria-hidden /> <span className="line-clamp-1">{r}</span>
            </li>
          ))}
        </ul>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <span className="font-display text-base font-bold tabular">{rupees(price)}</span>
          {item.deal && <Badge tone="brand">{item.deal.discount_pct}% off · Last Call</Badge>}
          <AvailabilityPill isOpen={item.availability.is_open} label={item.availability.label} />
          <div className="ml-auto flex items-center gap-1">
            {rid && vote !== "chosen" && (
              <>
                <button
                  type="button"
                  onClick={() => feedback.mutate("up")}
                  aria-pressed={vote === "up"}
                  aria-label="Good suggestion"
                  className={cn("grid size-8 place-items-center rounded-full transition-colors", vote === "up" ? "bg-success-50 text-success-700" : "text-ink-400 hover:bg-sand-100 hover:text-ink-700")}
                >
                  <ThumbsUp className="size-4" />
                </button>
                <button
                  type="button"
                  onClick={() => feedback.mutate("down")}
                  aria-pressed={vote === "down"}
                  aria-label="Not for me"
                  className={cn("grid size-8 place-items-center rounded-full transition-colors", vote === "down" ? "bg-danger-50 text-danger-600" : "text-ink-400 hover:bg-sand-100 hover:text-ink-700")}
                >
                  <ThumbsDown className="size-4" />
                </button>
                <Button size="sm" variant="dark" onClick={() => setConfirm(true)} className="ml-1 h-8">
                  Choose
                </Button>
              </>
            )}
            {vote === "chosen" && (
              <Badge tone="success">
                <Check className="size-3" /> Your pick
              </Badge>
            )}
          </div>
        </div>
      </div>

      <Modal open={confirm} onOpenChange={setConfirm} title={`Go with ${item.name}?`} description={`${item.restaurant.name} · ${rupees(price)}`} size="sm">
        <div className="space-y-4 p-6">
          <p className="text-sm text-ink-600">We&apos;ll remember this choice so future picks get sharper. This prototype doesn&apos;t place real orders.</p>
          <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-sand-200 p-3">
            <input type="checkbox" checked={logExpense} onChange={(e) => setLogExpense(e.target.checked)} className="mt-0.5 size-4 accent-brand-500" />
            <span className="text-sm">
              <span className="font-semibold">Log {rupees(price)} in Pocket</span>
              <span className="block text-xs text-ink-500">Keeps today&apos;s budget accurate.</span>
            </span>
          </label>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setConfirm(false)}>
              Cancel
            </Button>
            <Button onClick={() => choose.mutate()} loading={choose.isPending}>
              Confirm choice
            </Button>
          </div>
        </div>
      </Modal>
    </article>
  );
}
