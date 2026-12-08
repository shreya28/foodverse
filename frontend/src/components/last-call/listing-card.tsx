"use client";

import { motion } from "framer-motion";
import { Clock, MapPin } from "lucide-react";
import { DietMark, FoodImage } from "@/components/food/bits";
import { Button } from "@/components/ui/button";
import { Badge, Progress } from "@/components/ui/primitives";
import { cn, rupees, timeLabel } from "@/lib/format";
import type { Listing } from "@/lib/types";
import { countdownLabel, minutesUntil } from "./use-now";

const STATE: Record<Listing["state"], { label: string; tone: "success" | "info" | "neutral" | "danger" | "warning" }> = {
  collecting: { label: "Pickup open", tone: "success" },
  upcoming: { label: "Opens soon", tone: "info" },
  sold_out: { label: "Sold out", tone: "neutral" },
  expired: { label: "Closed", tone: "neutral" },
  paused: { label: "Paused", tone: "warning" },
  withdrawn: { label: "Withdrawn", tone: "danger" },
};

export function ListingCard({ listing: l, now, onReserve }: { listing: Listing; now: number; onReserve: (l: Listing) => void }) {
  const s = STATE[l.state];
  const reservable = l.state === "collecting" || l.state === "upcoming";
  const mins = minutesUntil(l.collect_until, now);
  const urgent = l.state === "collecting" && mins > 0 && mins <= 30;
  const soldPct = l.quantity_total ? ((l.quantity_total - l.remaining) / l.quantity_total) * 100 : 0;

  return (
    <motion.article
      layout="position"
      whileHover={reservable ? { y: -4 } : undefined}
      transition={{ duration: 0.22, ease: "easeOut" }}
      className={cn("flex flex-col overflow-hidden rounded-[20px] border border-sand-200 bg-white shadow-soft transition-shadow hover:shadow-lift", !reservable && "opacity-75")}
    >
      <div className="relative aspect-[16/10]">
        <FoodImage src={l.image_url} alt={l.title} className={cn("size-full", !reservable && "grayscale-[60%]")} sizes="(max-width: 640px) 90vw, (max-width: 1024px) 45vw, 30vw" />
        <div className="absolute left-3 top-3 flex flex-wrap gap-1.5">
          <Badge className="bg-brand-500 text-white shadow-brand">{l.discount_pct}% off</Badge>
          <Badge tone="white">Demo</Badge>
        </div>
        <Badge tone={s.tone} className="absolute right-3 top-3 bg-white/95">
          {s.label}
        </Badge>
      </div>
      <div className="flex flex-1 flex-col gap-3 p-4">
        <div>
          <div className="flex items-center gap-1.5">
            <DietMark diet={l.diet} />
            <h3 className="truncate text-[15px] font-bold">{l.title}</h3>
          </div>
          <p className="mt-0.5 flex items-center gap-1 truncate text-xs text-ink-500">
            <MapPin className="size-3" aria-hidden /> {l.restaurant.name} · {l.restaurant.area} · {l.restaurant.distance_km} km
          </p>
          <p className="mt-1.5 line-clamp-2 text-xs text-ink-600">{l.description}</p>
        </div>

        <div className="flex items-baseline gap-2">
          <span className="font-display text-xl font-bold tabular">{rupees(l.discounted_price)}</span>
          <span className="text-sm text-ink-400 line-through tabular">{rupees(l.original_price)}</span>
          <span className="ml-auto text-xs font-semibold text-success-700">Save {rupees(l.original_price - l.discounted_price)}</span>
        </div>

        <div>
          <div className="mb-1 flex justify-between text-xs">
            <span className="font-medium text-ink-700">{l.remaining > 0 ? `${l.remaining} of ${l.quantity_total} left` : "All portions taken"}</span>
            <span className={cn("inline-flex items-center gap-1 font-semibold", urgent ? "text-danger-600" : "text-ink-500")}>
              <Clock className="size-3" aria-hidden />
              {l.state === "upcoming" ? `From ${timeLabel(l.collect_from)}` : countdownLabel(l.collect_until, now)}
            </span>
          </div>
          <Progress value={soldPct} tone={l.remaining <= 2 && l.remaining > 0 ? "warning" : "brand"} label={`${Math.round(soldPct)}% reserved`} />
        </div>

        <p className="text-xs text-ink-500">
          Pickup {timeLabel(l.collect_from)} – {timeLabel(l.collect_until)}
        </p>

        <Button className="mt-auto w-full" variant={reservable ? "primary" : "outline"} disabled={!reservable} onClick={() => onReserve(l)}>
          {reservable ? "Reserve for pickup" : s.label}
        </Button>
      </div>
    </motion.article>
  );
}

export function ListingCardSkeleton() {
  return (
    <div className="overflow-hidden rounded-[20px] border border-sand-200 bg-white">
      <div className="skeleton aspect-[16/10]" />
      <div className="space-y-3 p-4">
        <div className="skeleton h-4 w-3/4 rounded-md" />
        <div className="skeleton h-3 w-1/2 rounded-md" />
        <div className="skeleton h-2 w-full rounded-full" />
        <div className="skeleton h-11 w-full rounded-full" />
      </div>
    </div>
  );
}
