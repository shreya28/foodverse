"use client";

import { AlertTriangle, Info, MapPin, Sparkles, Tag } from "lucide-react";
import Link from "next/link";
import { cn, label, CUISINE_LABELS, rupees, SLOT_LABELS } from "@/lib/format";
import { useItem, useToggleSave } from "@/lib/queries";
import type { FoodItem } from "@/lib/types";
import { Modal } from "@/components/ui/dialog";
import { Badge, ErrorState, Skeleton } from "@/components/ui/primitives";
import { Button, ButtonLink } from "@/components/ui/button";
import { AvailabilityPill, DietMark, FoodImage, MatchRing, PrepTime, SpiceMeter } from "./bits";
import { errorMessage } from "@/lib/api";

const FACTOR_LABELS = { preference: "Taste match", budget: "Budget fit", availability: "Availability", nutrition: "Nutrition fit" } as const;

export function NutritionPanel({ n, compact }: { n: NonNullable<FoodItem["nutrition"]>; compact?: boolean }) {
  const macros = [
    { k: "Calories", v: `${Math.round(n.calories)}`, unit: "kcal" },
    { k: "Protein", v: `${n.protein_g}`, unit: "g" },
    { k: "Carbs", v: `${n.carbs_g}`, unit: "g" },
    { k: "Fat", v: `${n.fat_g}`, unit: "g" },
    { k: "Fibre", v: `${n.fibre_g}`, unit: "g" },
  ];
  return (
    <div className="space-y-3">
      <div className={cn("grid gap-2", compact ? "grid-cols-5" : "grid-cols-3 sm:grid-cols-5")}>
        {macros.map((m) => (
          <div key={m.k} className="rounded-xl bg-sand-50 px-2 py-2.5 text-center">
            <p className="font-display text-base font-bold tabular">
              {m.v}
              <span className="ml-0.5 text-2xs font-medium text-ink-500">{m.unit}</span>
            </p>
            <p className="text-2xs text-ink-500">{m.k}</p>
          </div>
        ))}
      </div>
      <p className="flex items-start gap-1.5 text-xs text-ink-500">
        <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
        <span>
          {n.source_type === "verified" ? "Verified" : "Estimated"} per {n.serving}. {n.source_note}
        </span>
      </p>
    </div>
  );
}

export function FoodDetailModal({ id, onClose }: { id: string | null; onClose: () => void }) {
  const { data: item, isLoading, error, refetch } = useItem(id);
  const toggle = useToggleSave();

  return (
    <Modal open={!!id} onOpenChange={(o) => !o && onClose()} title={item?.name ?? "Dish details"} description={item ? `${item.restaurant.name} · ${item.restaurant.area}` : undefined} size="lg" hideHeader>
      {isLoading || !item ? (
        error ? (
          <div className="p-6">
            <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />
          </div>
        ) : (
          <div className="space-y-4 p-6">
            <Skeleton className="aspect-[16/9] w-full" />
            <Skeleton className="h-6 w-2/3" />
            <Skeleton className="h-4 w-1/2" />
          </div>
        )
      ) : (
        <div>
          <div className="relative">
            <FoodImage src={item.image_url} alt={item.name} className="aspect-[16/9] w-full sm:rounded-t-[24px]" sizes="(max-width: 640px) 100vw, 672px" priority />
            <div className="absolute left-4 top-4 flex gap-1.5">
              <Badge tone="white">Demo data</Badge>
              {item.deal && (
                <Badge className="bg-brand-500 text-white">
                  <Tag className="size-3" /> Last Call · {item.deal.discount_pct}% off
                </Badge>
              )}
            </div>
          </div>
          <div className="space-y-5 p-5 sm:p-6">
            <div className="flex items-start gap-4">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <DietMark diet={item.diet} />
                  <h2 className="font-display text-xl font-bold sm:text-2xl">{item.name}</h2>
                </div>
                <p className="mt-1 flex items-center gap-1 text-sm text-ink-500">
                  <MapPin className="size-3.5" aria-hidden /> {item.restaurant.name} · {item.restaurant.area} · {item.restaurant.distance_km} km
                </p>
              </div>
              {item.match?.percent != null && <MatchRing percent={item.match.percent} size={56} />}
            </div>

            {item.constraint_warning && (
              <div role="alert" className="flex items-start gap-2 rounded-xl bg-danger-50 px-3.5 py-3 text-sm text-danger-600">
                <AlertTriangle className="mt-0.5 size-4 shrink-0" /> {item.constraint_warning}
              </div>
            )}

            <p className="text-sm leading-relaxed text-ink-700">{item.description}</p>

            <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
              <span className="flex items-baseline gap-1.5">
                <span className="font-display text-2xl font-bold tabular">{rupees(item.deal?.price ?? item.price)}</span>
                {item.deal && <span className="text-sm text-ink-400 line-through">{rupees(item.price)}</span>}
              </span>
              <AvailabilityPill isOpen={item.availability.is_open} label={item.availability.label} />
              <PrepTime minutes={item.prep_minutes} />
              <SpiceMeter level={item.spice_level} />
            </div>

            <div className="flex flex-wrap gap-1.5">
              <Badge>{label(CUISINE_LABELS, item.cuisine)}</Badge>
              {item.meal_slots.map((s) => (
                <Badge key={s}>{SLOT_LABELS[s]}</Badge>
              ))}
              {item.flavour_tags.map((f) => (
                <Badge key={f} tone="brand">
                  {label({}, f)}
                </Badge>
              ))}
              {item.diet_tags.map((t) => (
                <Badge key={t} tone="success">
                  {label({ gluten_free: "Gluten-free" }, t)}
                </Badge>
              ))}
            </div>

            {item.match && item.match.reasons.length > 0 && (
              <section className="rounded-2xl border border-brand-100 bg-brand-50/60 p-4">
                <h3 className="mb-2 flex items-center gap-1.5 text-sm font-bold">
                  <Sparkles className="size-4 text-brand-500" /> Why it suits you
                </h3>
                <ul className="space-y-1 text-sm text-ink-700">
                  {item.match.reasons.map((r) => (
                    <li key={r} className="flex gap-2">
                      <span className="mt-2 size-1 shrink-0 rounded-full bg-brand-500" aria-hidden /> {r}
                    </li>
                  ))}
                </ul>
                {Object.keys(item.match.breakdown).length > 0 && (
                  <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {(Object.keys(FACTOR_LABELS) as (keyof typeof FACTOR_LABELS)[]).map((k) =>
                      item.match!.breakdown[k] != null ? (
                        <div key={k} className="rounded-xl bg-white px-3 py-2">
                          <p className="text-2xs text-ink-500">{FACTOR_LABELS[k]}</p>
                          <p className="font-display text-sm font-bold tabular">{Math.round((item.match!.breakdown[k] ?? 0) * 100)}%</p>
                        </div>
                      ) : null,
                    )}
                  </div>
                )}
              </section>
            )}

            {item.nutrition && (
              <section>
                <h3 className="mb-2 text-sm font-bold">Nutrition</h3>
                <NutritionPanel n={item.nutrition} />
                {item.nutrition.ingredients.length > 0 && (
                  <p className="mt-3 text-xs text-ink-600">
                    <span className="font-semibold">Key ingredients:</span> {item.nutrition.ingredients.join(", ")}
                  </p>
                )}
                {item.nutrition.allergens.length > 0 && (
                  <p className="mt-1 text-xs text-ink-600">
                    <span className="font-semibold">Contains:</span> {item.nutrition.allergens.join(", ")}
                  </p>
                )}
              </section>
            )}

            {item.more_from_restaurant && item.more_from_restaurant.length > 0 && (
              <section>
                <h3 className="mb-2 text-sm font-bold">More from {item.restaurant.name}</h3>
                <ul className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  {item.more_from_restaurant.map((m) => (
                    <li key={m.id} className="flex items-center gap-2.5 rounded-xl border border-sand-200 p-2">
                      <FoodImage src={m.image_url} alt={m.name} className="size-11 shrink-0 rounded-lg" sizes="44px" />
                      <span className="min-w-0">
                        <span className="block truncate text-xs font-semibold">{m.name}</span>
                        <span className="text-xs text-ink-500 tabular">{rupees(m.price)}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            <div className="sticky bottom-0 -mx-5 -mb-5 flex flex-wrap gap-2 border-t border-sand-100 bg-white/95 px-5 py-4 backdrop-blur sm:-mx-6 sm:-mb-6 sm:px-6">
              <Button variant={item.saved ? "secondary" : "outline"} onClick={() => toggle.mutate({ id: item.id, saved: item.saved })} loading={toggle.isPending}>
                {item.saved ? "Saved" : "Save dish"}
              </Button>
              <ButtonLink href={`/nutrilens?ids=${item.id}`} variant="outline" onClick={onClose}>
                Compare in NutriLens
              </ButtonLink>
              {item.deal ? (
                <ButtonLink href="/last-call" className="ml-auto" onClick={onClose}>
                  Reserve via Last Call
                </ButtonLink>
              ) : (
                <ButtonLink href={`/crave-ai?q=${encodeURIComponent(`Something like ${item.name}`)}`} className="ml-auto" onClick={onClose}>
                  <Sparkles className="size-4" /> Ask Crave AI
                </ButtonLink>
              )}
            </div>
            <p className="text-center text-2xs text-ink-400">
              Ordering is not available in this concept prototype. Menu, prices and availability are demo data. <Link href="/profile#about" className="underline" onClick={onClose}>Learn more</Link>
            </p>
          </div>
        </div>
      )}
    </Modal>
  );
}
