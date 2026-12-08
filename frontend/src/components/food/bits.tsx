"use client";

import { motion } from "framer-motion";
import { Clock, Flame, Heart, UtensilsCrossed } from "lucide-react";
import Image from "next/image";
import { useState } from "react";
import { cn } from "@/lib/format";
import type { Diet } from "@/lib/types";

/** Food photo with graceful fallback (never a broken image icon). */
export function FoodImage({ src, alt, className, sizes = "(max-width: 768px) 100vw, 33vw", priority }: { src: string; alt: string; className?: string; sizes?: string; priority?: boolean }) {
  const [failed, setFailed] = useState(false);
  if (failed || !src) {
    return (
      <div className={cn("grid place-items-center bg-gradient-to-br from-brand-100 via-sand-100 to-brand-50 text-brand-400", className)} role="img" aria-label={alt}>
        <UtensilsCrossed className="size-8" strokeWidth={1.5} />
      </div>
    );
  }
  return (
    <div className={cn("relative overflow-hidden bg-sand-100", className)}>
      <Image src={src} alt={alt} fill sizes={sizes} priority={priority} className="object-cover" onError={() => setFailed(true)} />
    </div>
  );
}

/** Indian food-label style veg / egg / non-veg mark. */
export function DietMark({ diet, className }: { diet: Diet; className?: string }) {
  const color = diet === "veg" ? "border-success-600 text-success-600" : diet === "egg" ? "border-warning-600 text-warning-600" : "border-danger-600 text-danger-600";
  const label = diet === "veg" ? "Vegetarian" : diet === "egg" ? "Contains egg" : "Non-vegetarian";
  return (
    <span className={cn("inline-grid size-4 shrink-0 place-items-center rounded-[4px] border-[1.5px] bg-white", color, className)} title={label} aria-label={label} role="img">
      {diet === "non_veg" ? (
        <span className="block size-0 border-x-[4px] border-b-[7px] border-x-transparent border-b-current" />
      ) : (
        <span className="block size-2 rounded-full bg-current" />
      )}
    </span>
  );
}

export function SpiceMeter({ level }: { level: number }) {
  return (
    <span className="inline-flex items-center gap-0.5" aria-label={`Spice level ${level} of 5`} title={`Spice ${level}/5`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <Flame key={i} className={cn("size-3", i <= level ? "fill-brand-500 text-brand-500" : "text-sand-300")} strokeWidth={2} aria-hidden />
      ))}
    </span>
  );
}

export function AvailabilityPill({ isOpen, label, className }: { isOpen: boolean; label: string; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-xs font-medium", isOpen ? "text-success-700" : "text-ink-500", className)}>
      <span className={cn("relative size-1.5 rounded-full", isOpen ? "bg-success-600" : "bg-ink-300")} aria-hidden />
      {label}
    </span>
  );
}

export function PrepTime({ minutes }: { minutes: number }) {
  return (
    <span className="inline-flex items-center gap-1 text-xs text-ink-500">
      <Clock className="size-3.5" aria-hidden /> {minutes} min
    </span>
  );
}

/** Circular personal-match score. */
export function MatchRing({ percent, size = 44, className }: { percent: number; size?: number; className?: string }) {
  const r = (size - 6) / 2;
  const c = 2 * Math.PI * r;
  return (
    <div className={cn("relative grid place-items-center", className)} style={{ width: size, height: size }} aria-label={`${percent}% match`} role="img">
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} strokeWidth={4} className="fill-white stroke-sand-100" />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          strokeWidth={4}
          strokeLinecap="round"
          className="fill-none stroke-brand-500"
          strokeDasharray={c}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - percent / 100) }}
          transition={{ duration: 0.8, ease: [0.22, 1, 0.36, 1] }}
        />
      </svg>
      <span className="absolute text-[11px] font-bold tabular text-ink-900">{percent}</span>
    </div>
  );
}

export function SaveButton({ saved, onClick, busy, className }: { saved: boolean; onClick: () => void; busy?: boolean; className?: string }) {
  return (
    <motion.button
      type="button"
      whileTap={{ scale: 0.85 }}
      onClick={(e) => {
        e.stopPropagation();
        e.preventDefault();
        onClick();
      }}
      disabled={busy}
      aria-pressed={saved}
      aria-label={saved ? "Remove from saved" : "Save dish"}
      className={cn("grid size-9 place-items-center rounded-full bg-white/95 shadow-soft backdrop-blur transition-colors hover:bg-white disabled:opacity-60", className)}
    >
      <Heart className={cn("size-4 transition-colors", saved ? "fill-brand-500 text-brand-500" : "text-ink-700")} />
    </motion.button>
  );
}
