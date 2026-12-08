"use client";

import { motion } from "framer-motion";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useRef } from "react";
import type { FoodItem } from "@/lib/types";
import { cn } from "@/lib/format";
import { FoodCard, FoodCardSkeleton } from "./food-card";

const container = { hidden: {}, show: { transition: { staggerChildren: 0.05 } } };
const child = { hidden: { opacity: 0, y: 12 }, show: { opacity: 1, y: 0, transition: { duration: 0.3, ease: "easeOut" as const } } };

export function FoodGrid({ items, onOpen, loading, count = 8, className }: { items?: FoodItem[]; onOpen: (id: string) => void; loading?: boolean; count?: number; className?: string }) {
  const grid = cn("grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4", className);
  if (loading || !items)
    return (
      <div className={grid} aria-busy="true" aria-label="Loading dishes">
        {Array.from({ length: count }).map((_, i) => (
          <FoodCardSkeleton key={i} />
        ))}
      </div>
    );
  return (
    <motion.div className={grid} variants={container} initial="hidden" animate="show">
      {items.map((it, i) => (
        <motion.div key={it.id} variants={child} className="h-full">
          <FoodCard item={it} onOpen={onOpen} priority={i < 4} className="h-full" />
        </motion.div>
      ))}
    </motion.div>
  );
}

/** Horizontal scroll rail with keyboard-accessible arrow buttons. */
export function FoodRail({ items, onOpen, loading, label }: { items?: FoodItem[]; onOpen: (id: string) => void; loading?: boolean; label: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const scroll = (dir: 1 | -1) => ref.current?.scrollBy({ left: dir * ref.current.clientWidth * 0.8, behavior: "smooth" });
  return (
    <div className="group/rail relative">
      <div ref={ref} role="list" aria-label={label} className="-mx-4 flex snap-x snap-mandatory gap-4 overflow-x-auto scroll-smooth px-4 pb-2 scrollbar-none sm:mx-0 sm:px-0">
        {(loading || !items ? Array.from({ length: 4 }) : items).map((it, i) => (
          <div key={it ? (it as FoodItem).id : i} role="listitem" className="w-[78%] shrink-0 snap-start sm:w-[46%] lg:w-[calc(25%-12px)]">
            {it ? <FoodCard item={it as FoodItem} onOpen={onOpen} compact className="h-full" /> : <FoodCardSkeleton compact />}
          </div>
        ))}
      </div>
      {items && items.length > 4 && (
        <>
          <button type="button" onClick={() => scroll(-1)} aria-label={`Scroll ${label} left`} className="absolute -left-4 top-[38%] hidden size-10 place-items-center rounded-full border border-sand-200 bg-white shadow-lift transition-opacity hover:bg-sand-50 lg:grid lg:opacity-0 lg:group-hover/rail:opacity-100 lg:focus-visible:opacity-100">
            <ChevronLeft className="size-4" />
          </button>
          <button type="button" onClick={() => scroll(1)} aria-label={`Scroll ${label} right`} className="absolute -right-4 top-[38%] hidden size-10 place-items-center rounded-full border border-sand-200 bg-white shadow-lift transition-opacity hover:bg-sand-50 lg:grid lg:opacity-0 lg:group-hover/rail:opacity-100 lg:focus-visible:opacity-100">
            <ChevronRight className="size-4" />
          </button>
        </>
      )}
    </div>
  );
}
