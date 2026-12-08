"use client";

import { motion } from "framer-motion";
import { Clock, MapPin, Star, Users } from "lucide-react";
import Link from "next/link";
import { FoodImage } from "@/components/food/bits";
import { Badge } from "@/components/ui/primitives";
import { durationLabel, rupees } from "@/lib/format";
import type { Experience } from "@/lib/types";

export const KIND_LABELS: Record<Experience["kind"], string> = {
  group_dining: "Group dining",
  birthday: "Birthday",
  food_trail: "Food trail",
  cuisine_discovery: "Cuisine discovery",
  outing: "Outing",
};

export const OCCASION_LABELS: Record<string, string> = {
  friends: "With friends",
  birthday: "Birthday",
  date: "Date",
  farewell: "Farewell",
  celebration: "Celebration",
  weekend: "Weekend",
};

export function ExperienceCard({ e, groupSize }: { e: Experience; groupSize?: number | null }) {
  return (
    <motion.article whileHover={{ y: -4 }} transition={{ duration: 0.22, ease: "easeOut" }} className="group h-full">
      <Link href={`/experiences/${e.slug}`} className="flex h-full flex-col overflow-hidden rounded-[20px] border border-sand-200 bg-white shadow-soft transition-shadow hover:shadow-lift">
        <div className="relative aspect-[16/10] overflow-hidden">
          <FoodImage src={e.image_url} alt={e.title} className="size-full transition-transform duration-500 ease-out group-hover:scale-[1.04]" sizes="(max-width: 640px) 90vw, (max-width: 1024px) 45vw, 30vw" />
          <div className="absolute left-3 top-3 flex gap-1.5">
            <Badge tone="white">{KIND_LABELS[e.kind]}</Badge>
            {e.is_demo && <Badge tone="dark">Demo</Badge>}
          </div>
          {e.demo_rating != null && (
            <span className="absolute bottom-3 left-3 inline-flex items-center gap-1 rounded-full bg-white/95 px-2 py-0.5 text-2xs font-bold shadow-soft" title="Demo rating (simulated)">
              <Star className="size-3 fill-success-600 text-success-600" /> {e.demo_rating.toFixed(1)} <span className="font-medium text-ink-500">demo</span>
            </span>
          )}
        </div>
        <div className="flex flex-1 flex-col gap-2 p-4">
          <h3 className="text-[15px] font-bold leading-snug">{e.title}</h3>
          <p className="line-clamp-2 text-xs text-ink-600">{e.summary}</p>
          <p className="flex items-center gap-1 truncate text-xs text-ink-500">
            <MapPin className="size-3" aria-hidden /> {e.venue_name} · {e.area}
          </p>
          <div className="mt-auto flex items-end justify-between gap-2 pt-2">
            <div>
              <span className="font-display text-lg font-bold tabular">{rupees(e.price_per_person)}</span>
              <span className="text-xs text-ink-500"> / person</span>
              {groupSize && e.estimated_total != null && <p className="text-xs text-ink-500 tabular">≈ {rupees(e.estimated_total)} for {groupSize}</p>}
            </div>
            <div className="flex flex-col items-end gap-1 text-xs text-ink-500">
              <span className="inline-flex items-center gap-1">
                <Users className="size-3.5" aria-hidden /> {e.min_group}–{e.max_group}
              </span>
              <span className="inline-flex items-center gap-1">
                <Clock className="size-3.5" aria-hidden /> {durationLabel(e.duration_minutes)}
              </span>
            </div>
          </div>
        </div>
      </Link>
    </motion.article>
  );
}

export function ExperienceCardSkeleton() {
  return (
    <div className="overflow-hidden rounded-[20px] border border-sand-200 bg-white">
      <div className="skeleton aspect-[16/10]" />
      <div className="space-y-2.5 p-4">
        <div className="skeleton h-4 w-3/4 rounded-md" />
        <div className="skeleton h-3 w-full rounded-md" />
        <div className="skeleton h-5 w-24 rounded-md" />
      </div>
    </div>
  );
}
