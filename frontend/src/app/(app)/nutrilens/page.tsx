"use client";

import { Check, Microscope, Plus, Search } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { DietMark, FoodImage } from "@/components/food/bits";
import { CompareView } from "@/components/nutrilens/compare-view";
import { useCompare, useNutritionSearch } from "@/components/nutrilens/nutrilens-api";
import { Button } from "@/components/ui/button";
import { Card, EmptyState, ErrorState, Skeleton } from "@/components/ui/primitives";
import { errorMessage } from "@/lib/api";
import { cn, rupees } from "@/lib/format";
import type { FoodItem } from "@/lib/types";

const MAX = 4;
const UUID = /^[0-9a-f-]{36}$/i;

function parseIds(raw: string | null) {
  return Array.from(new Set((raw ?? "").split(",").map((s) => s.trim()).filter((s) => UUID.test(s)))).slice(0, MAX);
}

function NutriLens() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const ids = useMemo(() => parseIds(params.get("ids")), [params]);

  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setQ(search.trim()), 250);
    return () => clearTimeout(t);
  }, [search]);

  const results = useNutritionSearch(q);
  const all = useNutritionSearch(""); // lookup for names of selected dishes
  const compare = useCompare(ids);

  const lookup = useMemo(() => {
    const m = new Map<string, FoodItem>();
    for (const it of [...(all.data?.items ?? []), ...(results.data?.items ?? []), ...(compare.data?.items ?? [])]) m.set(it.id, it);
    return m;
  }, [all.data, results.data, compare.data]);

  function setIds(next: string[]) {
    const qs = next.length ? `?ids=${next.join(",")}` : "";
    router.replace(`${pathname}${qs}`, { scroll: false });
  }

  function toggle(id: string) {
    if (ids.includes(id)) return setIds(ids.filter((x) => x !== id));
    if (ids.length >= MAX) {
      toast.info(`You can compare up to ${MAX} dishes`, { description: "Remove one to add another." });
      return;
    }
    setIds([...ids, id]);
  }

  const selected = ids.map((id) => lookup.get(id)).filter(Boolean) as FoodItem[];

  return (
    <div className="space-y-6">
      <header>
        <p className="mb-1 flex items-center gap-1.5 text-2xs font-semibold uppercase tracking-[0.14em] text-brand-600">
          <Microscope className="size-3.5" /> Swiggy NutriLens
        </p>
        <h1 className="font-display text-3xl font-extrabold">Compare what you&apos;re about to eat</h1>
        <p className="mt-1 max-w-2xl text-sm text-ink-500">Pick two to four dishes to see calories, protein, cost per gram of protein and which suits your Food DNA. Values are recipe estimates, not lab tests.</p>
      </header>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[340px_minmax(0,1fr)]">
        {/* Picker */}
        <Card className="h-fit p-4 lg:sticky lg:top-36">
          <div className="relative">
            <label htmlFor="nutri-search" className="sr-only">
              Search dishes
            </label>
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-400" aria-hidden />
            <input
              id="nutri-search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              maxLength={80}
              placeholder="Search paneer, biryani, oats…"
              className="h-10 w-full rounded-full border border-sand-200 bg-sand-50 pl-9 pr-3 text-sm placeholder:text-ink-400 focus:border-brand-500 focus:bg-white focus:outline-none focus:ring-4 focus:ring-brand-500/15"
            />
          </div>
          <p className="mt-2 px-1 text-xs text-ink-500" aria-live="polite">
            {ids.length}/{MAX} selected{ids.length === 1 ? " · pick one more to compare" : ""}
          </p>
          <div className="mt-2 max-h-[60vh] overflow-y-auto pr-1">
            {results.error ? (
              <ErrorState message={errorMessage(results.error)} onRetry={() => results.refetch()} />
            ) : results.isLoading ? (
              <div className="space-y-2">
                {[0, 1, 2, 3, 4].map((i) => (
                  <Skeleton key={i} className="h-14" />
                ))}
              </div>
            ) : results.data?.items.length === 0 ? (
              <p className="py-8 text-center text-sm text-ink-500">No dishes match “{q}”.</p>
            ) : (
              <ul className="space-y-1">
                {results.data?.items.map((it) => {
                  const on = ids.includes(it.id);
                  return (
                    <li key={it.id}>
                      <button
                        type="button"
                        onClick={() => toggle(it.id)}
                        aria-pressed={on}
                        className={cn("flex w-full items-center gap-3 rounded-xl p-2 text-left transition-colors", on ? "bg-brand-50" : "hover:bg-sand-50")}
                      >
                        <FoodImage src={it.image_url} alt="" className="size-11 shrink-0 rounded-lg" sizes="44px" />
                        <span className="min-w-0 flex-1">
                          <span className="flex items-center gap-1.5">
                            <DietMark diet={it.diet} className="size-3.5" />
                            <span className="truncate text-sm font-semibold">{it.name}</span>
                          </span>
                          <span className="block truncate text-xs text-ink-500">
                            {it.nutrition ? `${Math.round(it.nutrition.calories)} kcal · ${it.nutrition.protein_g} g protein · ` : ""}
                            {rupees(it.price)}
                          </span>
                        </span>
                        <span className={cn("grid size-7 shrink-0 place-items-center rounded-full border transition-colors", on ? "border-brand-500 bg-brand-500 text-white" : "border-sand-300 text-ink-500")} aria-hidden>
                          {on ? <Check className="size-3.5" strokeWidth={3} /> : <Plus className="size-3.5" />}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </Card>

        {/* Comparison */}
        <div className="min-w-0">
          {selected.length > 0 && (
            <div className="mb-4 flex flex-wrap items-center gap-2">
              {selected.map((it) => (
                <span key={it.id} className="inline-flex items-center gap-1.5 rounded-full border border-sand-200 bg-white py-1 pl-3 pr-1 text-xs font-semibold">
                  {it.name}
                  <button type="button" onClick={() => toggle(it.id)} className="grid size-6 place-items-center rounded-full hover:bg-sand-100" aria-label={`Remove ${it.name}`}>
                    ×
                  </button>
                </span>
              ))}
              <Button variant="ghost" size="sm" onClick={() => setIds([])}>
                Clear all
              </Button>
            </div>
          )}

          {ids.length < 2 ? (
            <EmptyState
              icon={<Microscope className="size-6" />}
              title={ids.length === 1 ? "Add one more dish" : "Pick dishes to compare"}
              description={ids.length === 1 ? "Choose another dish from the list to see them side by side." : "Search on the left and select two to four dishes. NutriLens highlights the winner for each measure."}
            />
          ) : compare.error ? (
            <ErrorState message={errorMessage(compare.error)} onRetry={() => compare.refetch()} />
          ) : !compare.data ? (
            <div className="space-y-4">
              <Skeleton className="h-20 rounded-2xl" />
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                {ids.map((id) => (
                  <Skeleton key={id} className="h-56 rounded-[20px]" />
                ))}
              </div>
              <Skeleton className="h-80 rounded-[20px]" />
            </div>
          ) : (
            <div className={cn("transition-opacity", compare.isFetching && "opacity-70")}>
              <CompareView data={compare.data} onRemove={toggle} />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function NutriLensPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 rounded-[20px]" />}>
      <NutriLens />
    </Suspense>
  );
}
