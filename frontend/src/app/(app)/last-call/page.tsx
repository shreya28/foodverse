"use client";

import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { BadgePercent, Clock, Leaf, ShoppingBag } from "lucide-react";
import { useState } from "react";
import { ListingCard, ListingCardSkeleton } from "@/components/last-call/listing-card";
import { ReservationList } from "@/components/last-call/reservation-list";
import { ReserveModal } from "@/components/last-call/reserve-modal";
import { useNow } from "@/components/last-call/use-now";
import { Badge, Chip, EmptyState, ErrorState, SectionHeader, Segmented } from "@/components/ui/primitives";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import { rupees } from "@/lib/format";
import type { Diet, Listing } from "@/lib/types";

type Sort = "ending_soon" | "biggest_discount" | "lowest_price";
const DIETS: { value: Diet | null; label: string }[] = [
  { value: null, label: "All" },
  { value: "veg", label: "Veg" },
  { value: "egg", label: "Egg" },
  { value: "non_veg", label: "Non-veg" },
];

const container = { hidden: {}, show: { transition: { staggerChildren: 0.05 } } };
const child = { hidden: { opacity: 0, y: 12 }, show: { opacity: 1, y: 0, transition: { duration: 0.3, ease: "easeOut" as const } } };

export default function LastCallPage() {
  const [diet, setDiet] = useState<Diet | null>(null);
  const [sort, setSort] = useState<Sort>("ending_soon");
  const [includeClosed, setIncludeClosed] = useState(false);
  const [reserving, setReserving] = useState<Listing | null>(null);
  const now = useNow(30_000);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["last-call", "listings", diet, sort, includeClosed],
    queryFn: () => api.get<{ listings: Listing[]; potential_savings: number; is_simulated: boolean }>("/api/last-call/listings", { diet, sort, include_closed: includeClosed }),
    refetchInterval: 60_000,
  });
  const listings = data?.listings ?? [];
  const live = listings.filter((l) => l.state === "collecting").length;

  return (
    <div className="space-y-10">
      <section className="hero-glow relative overflow-hidden rounded-[28px] border border-sand-200 bg-white px-5 py-8 shadow-soft sm:px-10">
        <div className="relative max-w-2xl">
          <div className="mb-3 flex flex-wrap gap-2">
            <Badge tone="brand">
              <BadgePercent className="size-3" /> Last Call
            </Badge>
            <Badge>Demo inventory · simulated</Badge>
          </div>
          <h1 className="font-display text-3xl font-extrabold leading-tight sm:text-4xl">Good food, last-minute prices.</h1>
          <p className="mt-2 text-[15px] text-ink-600">
            Campus kitchens list surplus portions near closing time at a discount. Reserve, show your pickup code, pay at the counter. Less waste, more money left in your Pocket.
          </p>
          <ul className="mt-5 grid gap-2 text-sm sm:grid-cols-3">
            {[
              { icon: Clock, t: "Short pickup windows" },
              { icon: ShoppingBag, t: "Pickup only, no delivery" },
              { icon: Leaf, t: "Food that would be wasted" },
            ].map((f) => (
              <li key={f.t} className="flex items-center gap-2 rounded-xl bg-sand-50 px-3 py-2 text-ink-700">
                <f.icon className="size-4 text-brand-500" aria-hidden /> {f.t}
              </li>
            ))}
          </ul>
          <p className="mt-4 text-xs text-ink-500">Concept prototype: listings are demo data and no real food is reserved.</p>
        </div>
      </section>

      <section>
        <SectionHeader
          title="Available now"
          description={data ? `${live} deal${live === 1 ? "" : "s"} open for pickup · up to ${rupees(data.potential_savings)} in savings on offer` : "Loading deals…"}
        />
        <div className="mb-5 flex flex-wrap items-center gap-2">
          <div className="flex gap-2 overflow-x-auto scrollbar-none" role="group" aria-label="Diet filter">
            {DIETS.map((d) => (
              <Chip key={d.label} selected={diet === d.value} onClick={() => setDiet(d.value)}>
                {d.label}
              </Chip>
            ))}
          </div>
          <Segmented
            ariaLabel="Sort deals"
            value={sort}
            onChange={setSort}
            options={[
              { value: "ending_soon", label: "Ending soon" },
              { value: "biggest_discount", label: "Biggest discount" },
              { value: "lowest_price", label: "Lowest price" },
            ]}
          />
          <label className="ml-auto flex cursor-pointer items-center gap-2 text-sm text-ink-700">
            <input type="checkbox" checked={includeClosed} onChange={(e) => setIncludeClosed(e.target.checked)} className="size-4 accent-brand-500" />
            Show closed deals
          </label>
        </div>

        {error ? (
          <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />
        ) : isLoading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[0, 1, 2].map((i) => (
              <ListingCardSkeleton key={i} />
            ))}
          </div>
        ) : listings.length === 0 ? (
          <EmptyState
            icon={<BadgePercent className="size-6" />}
            title="No deals match right now"
            description="Surplus portions appear near closing time. Try another diet filter or check back later tonight."
            action={
              diet ? (
                <Button variant="outline" onClick={() => setDiet(null)}>
                  Clear filter
                </Button>
              ) : undefined
            }
          />
        ) : (
          <motion.div key={`${diet}-${sort}-${includeClosed}`} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" variants={container} initial="hidden" animate="show">
            {listings.map((l) => (
              <motion.div key={l.id} variants={child} className="h-full">
                <ListingCard listing={l} now={now} onReserve={setReserving} />
              </motion.div>
            ))}
          </motion.div>
        )}
      </section>

      <section>
        <SectionHeader title="My reservations" description="Show the pickup code at the counter. Cancel if your plans change." />
        <ReservationList limit={5} emptyCta={false} />
      </section>

      <ReserveModal listing={reserving} onClose={() => setReserving(null)} />
    </div>
  );
}
