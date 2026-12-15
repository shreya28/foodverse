"use client";

import { Bike, Radio, Star } from "lucide-react";
import { DietMark, FoodImage } from "@/components/food/bits";
import { Badge, Card } from "@/components/ui/primitives";
import { price } from "@/lib/format";
import type { LiveDish, LiveResult } from "@/lib/types";

export function LiveBadge() {
  return (
    <Badge tone="success" title="Fetched just now from Swiggy through its MCP server">
      <Radio className="size-3" aria-hidden /> Live from Swiggy
    </Badge>
  );
}

export function LiveDishCard({ d }: { d: LiveDish }) {
  const rating = d.rating ?? d.restaurant.rating;
  return (
    <Card className="flex min-w-0 gap-3 p-3">
      <FoodImage src={d.image_url ?? ""} alt={d.name} className="size-20 shrink-0 rounded-2xl" sizes="80px" />
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="flex items-center gap-1.5 truncate font-semibold">
              <DietMark diet={d.veg ? "veg" : "non_veg"} /> {d.name}
            </p>
            <p className="truncate text-xs text-ink-500">
              {d.restaurant.name}
              {d.restaurant.area && ` · ${d.restaurant.area}`}
              {d.restaurant.distance_km != null && ` · ${d.restaurant.distance_km} km`}
            </p>
          </div>
          <p className="shrink-0 font-display font-bold tabular">{price(d.price)}</p>
        </div>
        <div className="mt-1.5 flex flex-wrap gap-1">
          {d.delivery_minutes != null && (
            <Badge tone="neutral">
              <Bike className="size-3" aria-hidden /> ~{Math.round(d.delivery_minutes)} min
            </Badge>
          )}
          {rating != null && (
            <Badge tone="neutral">
              <Star className="size-3" aria-hidden /> {rating}
            </Badge>
          )}
          {d.badge && <Badge tone="brand">{d.badge}</Badge>}
          {d.sponsored && <Badge tone="warning">Sponsored on Swiggy</Badge>}
        </div>
      </div>
    </Card>
  );
}

/** "Live on Swiggy near campus" block under a Crave AI reply (MCP mode only). */
export function LiveSection({ live }: { live: LiveResult }) {
  if (!live.available) {
    return <p className="rounded-xl bg-sand-100 px-3 py-2 text-2xs text-ink-600">{live.reason}</p>;
  }
  if (!live.dishes.length) {
    return <p className="rounded-xl bg-sand-100 px-3 py-2 text-2xs text-ink-600">No live Swiggy dish near campus passed your rules for this request.</p>;
  }
  return (
    <section aria-label="Live on Swiggy near campus" className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-sm font-semibold">Live on Swiggy near campus</p>
        <LiveBadge />
        <span className="text-2xs text-ink-500">
          {live.dishes.length} of {live.considered} passed your rules · searched {live.queries.map((q) => `"${q}"`).join(", ")}
        </span>
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-2 md:grid-cols-2">
        {live.dishes.map((d) => (
          <LiveDishCard key={d.id} d={d} />
        ))}
      </div>
      <p className="text-2xs text-ink-500">{live.source_note} Order in the Swiggy app; FoodVerse doesn&apos;t place orders.</p>
    </section>
  );
}
