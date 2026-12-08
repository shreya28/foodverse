"use client";

import { motion } from "framer-motion";
import { Star, Tag } from "lucide-react";
import { cn, rupees } from "@/lib/format";
import { useToggleSave } from "@/lib/queries";
import type { FoodItem } from "@/lib/types";
import { Badge } from "@/components/ui/primitives";
import { AvailabilityPill, DietMark, FoodImage, MatchRing, PrepTime, SaveButton } from "./bits";

const TAG_LABELS: Record<string, string> = { vegan: "Vegan", jain: "Jain", gluten_free: "Gluten-free" };

export function FoodCard({
  item,
  onOpen,
  className,
  compact,
  priority,
}: {
  item: FoodItem;
  onOpen: (id: string) => void;
  className?: string;
  compact?: boolean;
  priority?: boolean;
}) {
  const toggle = useToggleSave();
  const price = item.match?.effective_price ?? item.deal?.price ?? item.price;
  const pct = item.match?.percent;
  const protein = item.nutrition?.protein_g;

  return (
    <motion.article
      layout="position"
      whileHover={{ y: -4 }}
      transition={{ duration: 0.22, ease: "easeOut" }}
      className={cn("group relative flex flex-col overflow-hidden rounded-[20px] border border-sand-200 bg-white shadow-soft transition-shadow duration-300 hover:border-sand-300 hover:shadow-lift", className)}
    >
      <button type="button" onClick={() => onOpen(item.id)} className="absolute inset-0 z-[1] rounded-[20px]" aria-label={`View ${item.name} from ${item.restaurant.name}`} />
      <div className={cn("relative overflow-hidden", compact ? "aspect-[16/10]" : "aspect-[4/3]")}>
        <FoodImage src={item.image_url} alt={item.name} priority={priority} className="size-full transition-transform duration-500 ease-out group-hover:scale-[1.04]" sizes="(max-width: 640px) 90vw, (max-width: 1024px) 45vw, 25vw" />
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-ink-950/35 to-transparent" />
        <div className="absolute left-3 top-3 flex flex-wrap gap-1.5">
          {item.deal && (
            <Badge tone="brand" className="bg-brand-500 text-white shadow-brand">
              <Tag className="size-3" /> {item.deal.discount_pct}% off · Last Call
            </Badge>
          )}
        </div>
        <SaveButton saved={item.saved} busy={toggle.isPending} onClick={() => toggle.mutate({ id: item.id, saved: item.saved })} className="absolute right-3 top-3 z-[2]" />
        {item.demo_rating != null && (
          <span className="absolute bottom-3 left-3 inline-flex items-center gap-1 rounded-full bg-white/95 px-2 py-0.5 text-2xs font-bold text-ink-900 shadow-soft" title="Demo rating (simulated)">
            <Star className="size-3 fill-success-600 text-success-600" /> {item.demo_rating.toFixed(1)}
          </span>
        )}
      </div>

      <div className="flex flex-1 flex-col gap-2 p-4">
        <div className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1.5">
              <DietMark diet={item.diet} />
              <h3 className="truncate text-[15px] font-bold leading-snug">{item.name}</h3>
            </div>
            <p className="mt-0.5 truncate text-xs text-ink-500">
              {item.restaurant.name} · {item.restaurant.distance_km} km
            </p>
          </div>
          {pct != null && <MatchRing percent={pct} size={40} />}
        </div>

        {!compact && item.match?.reasons?.[0] && <p className="line-clamp-1 text-xs text-ink-600">{item.match.reasons[0]}</p>}

        <div className="mt-auto flex items-end justify-between gap-2 pt-1">
          <div className="flex items-baseline gap-1.5">
            <span className="font-display text-lg font-bold tabular text-ink-900">{rupees(price)}</span>
            {item.deal && <span className="text-xs text-ink-400 line-through tabular">{rupees(item.price)}</span>}
          </div>
          <div className="flex flex-col items-end gap-1">
            <AvailabilityPill isOpen={item.availability.is_open} label={item.availability.label} />
            <div className="flex items-center gap-2">
              <PrepTime minutes={item.prep_minutes} />
              {protein != null && protein >= 20 && <span className="text-xs font-medium text-ink-600">{Math.round(protein)} g protein</span>}
            </div>
          </div>
        </div>
        {!compact && item.diet_tags.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {item.diet_tags.map((t) => (
              <Badge key={t} tone="success">
                {TAG_LABELS[t] ?? t}
              </Badge>
            ))}
          </div>
        )}
      </div>
    </motion.article>
  );
}

export function FoodCardSkeleton({ compact }: { compact?: boolean }) {
  return (
    <div className="overflow-hidden rounded-[20px] border border-sand-200 bg-white">
      <div className={cn("skeleton", compact ? "aspect-[16/10]" : "aspect-[4/3]")} />
      <div className="space-y-2.5 p-4">
        <div className="skeleton h-4 w-3/4 rounded-md" />
        <div className="skeleton h-3 w-1/2 rounded-md" />
        <div className="flex justify-between pt-2">
          <div className="skeleton h-5 w-16 rounded-md" />
          <div className="skeleton h-4 w-20 rounded-md" />
        </div>
      </div>
    </div>
  );
}
