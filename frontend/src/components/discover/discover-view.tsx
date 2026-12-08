"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Clock3, Moon, Search, SearchX, SlidersHorizontal, X } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { FoodDetailModal } from "@/components/food/food-detail";
import { FoodGrid } from "@/components/food/food-grid";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { Badge, Chip, EmptyState, ErrorState, Select } from "@/components/ui/primitives";
import { api, errorMessage } from "@/lib/api";
import { useDemoClock } from "@/lib/demo-clock";
import { CUISINE_LABELS, cn } from "@/lib/format";
import { useDiscoverContext } from "@/lib/queries";
import type { DataSource, FoodItem } from "@/lib/types";

type Result = { items: FoodItem[]; total: number; page: number; page_size: number; hidden_by_food_dna: number; data_source: DataSource };

const SLOTS = [
  { v: "now", l: "Right now" },
  { v: "breakfast", l: "Breakfast" },
  { v: "lunch", l: "Lunch" },
  { v: "evening", l: "Evening" },
  { v: "late_night", l: "Late night" },
];
const DIETS = [
  { v: "veg", l: "Veg" },
  { v: "egg", l: "Egg" },
  { v: "non_veg", l: "Non-veg" },
  { v: "vegan", l: "Vegan" },
  { v: "jain", l: "Jain" },
];
const PRICES = [
  { v: "100", l: "Under ₹100" },
  { v: "150", l: "Under ₹150" },
  { v: "250", l: "Under ₹250" },
];
const SORTS = [
  { v: "match", l: "Best match" },
  { v: "price_asc", l: "Price: low to high" },
  { v: "price_desc", l: "Price: high to low" },
  { v: "prep_time", l: "Fastest prep" },
  { v: "protein", l: "Most protein" },
  { v: "rating", l: "Demo rating" },
];
const PAGE_SIZE = 24;

/** All filters live in the URL so results are shareable and the back button works. */
function useFilters() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const get = (k: string) => params.get(k) ?? "";
  const set = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(patch)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    if (!("page" in patch)) next.delete("page");
    const qs = next.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  };
  return { params, get, set };
}

export function DiscoverView() {
  const { at } = useDemoClock();
  const { params, get, set } = useFilters();
  const { data: ctx } = useDiscoverContext();
  const [open, setOpen] = useState<string | null>(null);
  const [mobileFilters, setMobileFilters] = useState(false);
  const [q, setQ] = useState(get("q"));

  // Keep the box in sync when the header search changes the URL.
  const urlQ = get("q");
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- mirror external URL changes into the input
    setQ(urlQ);
  }, [urlQ]);

  // Debounced search into the URL.
  useEffect(() => {
    if (q === urlQ) return;
    const t = setTimeout(() => set({ q: q.trim() || null }), 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- set is stable enough; only react to typing
  }, [q]);

  const page = Math.max(1, Number(get("page")) || 1);
  const qs = params.toString();
  const query = useMemo(
    () => ({
      q: get("q"),
      slot: get("slot") || "now",
      cuisine: get("cuisine"),
      diet: get("diet"),
      max_price: get("max_price"),
      open_now: get("open_now") === "1",
      high_protein: get("high_protein") === "1",
      deals_only: get("deals_only") === "1",
      sort: get("sort") || "match",
      at,
      page,
      page_size: PAGE_SIZE,
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- derived from the URL string
    [qs, at, page],
  );

  const { data, isLoading, isFetching, error, refetch } = useQuery({
    queryKey: ["discover", query],
    queryFn: () => api.get<Result>("/api/discover/items", query),
    placeholderData: keepPreviousData,
  });

  const activeCount = ["cuisine", "diet", "max_price", "open_now", "high_protein", "deals_only"].filter((k) => get(k)).length + (get("slot") && get("slot") !== "now" ? 1 : 0);
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  const filters = (
    <div className="space-y-5">
      <FilterGroup label="When">
        {SLOTS.map((s) => (
          <Chip key={s.v} selected={(get("slot") || "now") === s.v} onClick={() => set({ slot: s.v === "now" ? null : s.v })} icon={s.v === "late_night" ? <Moon className="size-3.5" /> : s.v === "now" ? <Clock3 className="size-3.5" /> : undefined}>
            {s.l}
          </Chip>
        ))}
      </FilterGroup>
      <FilterGroup label="Diet">
        {DIETS.map((d) => (
          <Chip key={d.v} selected={get("diet") === d.v} onClick={() => set({ diet: get("diet") === d.v ? null : d.v })}>
            {d.l}
          </Chip>
        ))}
      </FilterGroup>
      <FilterGroup label="Budget">
        {PRICES.map((p) => (
          <Chip key={p.v} selected={get("max_price") === p.v} onClick={() => set({ max_price: get("max_price") === p.v ? null : p.v })}>
            {p.l}
          </Chip>
        ))}
      </FilterGroup>
      <FilterGroup label="Cuisine">
        {Object.entries(CUISINE_LABELS).map(([k, l]) => (
          <Chip key={k} selected={get("cuisine") === k} onClick={() => set({ cuisine: get("cuisine") === k ? null : k })}>
            {l}
          </Chip>
        ))}
      </FilterGroup>
      <FilterGroup label="More">
        <Chip selected={get("open_now") === "1"} onClick={() => set({ open_now: get("open_now") ? null : "1" })}>
          Open now only
        </Chip>
        <Chip selected={get("high_protein") === "1"} onClick={() => set({ high_protein: get("high_protein") ? null : "1" })}>
          High protein
        </Chip>
        <Chip selected={get("deals_only") === "1"} onClick={() => set({ deals_only: get("deals_only") ? null : "1" })}>
          Last Call deals
        </Chip>
      </FilterGroup>
    </div>
  );

  return (
    <div>
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="mb-1 text-2xs font-semibold uppercase tracking-[0.14em] text-brand-600">24/7 Discover</p>
          <h1 className="font-display text-3xl font-extrabold">What&apos;s good right now</h1>
          {ctx && (
            <p className="mt-1 flex items-center gap-1.5 text-sm text-ink-500">
              <span className={cn("size-1.5 rounded-full", ctx.open_restaurants ? "bg-success-600" : "bg-ink-300")} aria-hidden />
              {ctx.weekday} {ctx.local_time} · {ctx.open_restaurants} of {ctx.total_restaurants} campus kitchens open · {ctx.slot_label}
            </p>
          )}
        </div>
        {data && <Badge title={data.data_source.note}>{data.data_source.label}</Badge>}
      </div>

      <div className="mb-5 flex gap-2">
        <div className="relative flex-1">
          <label htmlFor="discover-q" className="sr-only">
            Search dishes, restaurants or cuisines
          </label>
          <Search className="pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-ink-400" aria-hidden />
          <input
            id="discover-q"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search dosa, paneer, Midnight Biryani…"
            className="h-12 w-full rounded-full border border-sand-200 bg-white pl-11 pr-10 text-sm shadow-soft placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-500/15"
          />
          {q && (
            <button type="button" onClick={() => setQ("")} className="absolute right-3 top-1/2 grid size-7 -translate-y-1/2 place-items-center rounded-full text-ink-500 hover:bg-sand-100" aria-label="Clear search">
              <X className="size-4" />
            </button>
          )}
        </div>
        <label htmlFor="discover-sort" className="sr-only">
          Sort by
        </label>
        <Select id="discover-sort" value={get("sort") || "match"} onChange={(e) => set({ sort: e.target.value === "match" ? null : e.target.value })} className="hidden h-12 w-48 rounded-full sm:block">
          {SORTS.map((s) => (
            <option key={s.v} value={s.v}>
              {s.l}
            </option>
          ))}
        </Select>
        <Button variant="outline" className="h-12 lg:hidden" onClick={() => setMobileFilters(true)} aria-label="Filters">
          <SlidersHorizontal className="size-4" />
          {activeCount > 0 && <span className="grid size-5 place-items-center rounded-full bg-brand-500 text-2xs text-white">{activeCount}</span>}
        </Button>
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-8 lg:grid-cols-[260px_minmax(0,1fr)]">
        <aside className="hidden lg:block" aria-label="Filters">
          <div className="sticky top-36">
            {filters}
            {activeCount > 0 && (
              <Button variant="ghost" size="sm" className="mt-4" onClick={() => set({ slot: null, diet: null, max_price: null, cuisine: null, open_now: null, high_protein: null, deals_only: null })}>
                Clear filters
              </Button>
            )}
          </div>
        </aside>

        <section aria-live="polite" aria-busy={isFetching}>
          <p className="mb-3 text-sm text-ink-500">
            {data ? (
              <>
                <span className="font-semibold text-ink-800">{data.total}</span> {data.total === 1 ? "dish" : "dishes"}
                {get("q") && (
                  <>
                    {" "}
                    for &ldquo;{get("q")}&rdquo;
                  </>
                )}
                {data.hidden_by_food_dna > 0 && (
                  <>
                    {" "}
                    · {data.hidden_by_food_dna} hidden by your{" "}
                    <a href="/food-dna" className="font-medium text-brand-600 hover:underline">
                      Food DNA
                    </a>{" "}
                    (diet, allergies, dislikes)
                  </>
                )}
                {isFetching && " · updating…"}
              </>
            ) : (
              "Finding dishes…"
            )}
          </p>
          {error ? (
            <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />
          ) : data && data.items.length === 0 ? (
            <EmptyState
              icon={<SearchX className="size-6" />}
              title="Nothing matches those filters"
              description={get("open_now") ? "Few kitchens are open at this hour. Try including closed kitchens or a different slot." : "Try removing a filter or searching for something broader."}
              action={
                <Button variant="outline" onClick={() => set({ q: null, slot: null, diet: null, max_price: null, cuisine: null, open_now: null, high_protein: null, deals_only: null })}>
                  Reset everything
                </Button>
              }
            />
          ) : (
            <div className={cn("transition-opacity duration-200", isFetching && !isLoading && "opacity-60")}>
              <FoodGrid items={data?.items} loading={isLoading} onOpen={setOpen} className="xl:grid-cols-3" />
            </div>
          )}
          {data && pages > 1 && (
            <nav aria-label="Pagination" className="mt-8 flex items-center justify-center gap-2">
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => set({ page: String(page - 1) })}>
                Previous
              </Button>
              <span className="px-3 text-sm text-ink-500 tabular">
                Page {page} of {pages}
              </span>
              <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => set({ page: String(page + 1) })}>
                Next
              </Button>
            </nav>
          )}
        </section>
      </div>

      <Modal open={mobileFilters} onOpenChange={setMobileFilters} title="Filters" size="sm">
        <div className="space-y-5 p-5">
          <div className="sm:hidden">
            <label htmlFor="discover-sort-m" className="mb-2 block text-2xs font-semibold uppercase tracking-wider text-ink-500">
              Sort
            </label>
            <Select id="discover-sort-m" value={get("sort") || "match"} onChange={(e) => set({ sort: e.target.value === "match" ? null : e.target.value })}>
              {SORTS.map((s) => (
                <option key={s.v} value={s.v}>
                  {s.l}
                </option>
              ))}
            </Select>
          </div>
          {filters}
          <Button className="w-full" onClick={() => setMobileFilters(false)}>
            Show {data?.total ?? ""} dishes
          </Button>
        </div>
      </Modal>
      <FoodDetailModal id={open} onClose={() => setOpen(null)} />
    </div>
  );
}

function FilterGroup({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <fieldset>
      <legend className="mb-2 text-2xs font-semibold uppercase tracking-wider text-ink-500">{label}</legend>
      <div className="flex flex-wrap gap-2">{children}</div>
    </fieldset>
  );
}
