"use client";

import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Heart, History, Pencil, ShieldAlert, Sparkles, ThumbsDown, ThumbsUp } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import { CATEGORY_LABELS, dateLabel, label, rupees } from "@/lib/format";
import type { FoodDna } from "@/lib/types";
import { FoodImage, SpiceMeter } from "@/components/food/bits";
import { Button, ButtonLink } from "@/components/ui/button";
import { Badge, Card, EmptyState, ErrorState, SectionHeader, Skeleton } from "@/components/ui/primitives";
import { LearnedTaste } from "./learned-taste";
import { ALLERGENS, CATEGORIES, CUISINES, DIETS, labelOf, PRIORITIES, SLOTS, SPICE_LEVELS } from "./options";

type Insights = {
  favourite_dishes: { id: string; name: string; restaurant: string; image_url: string; price: number; cuisine: string }[];
  frequent_categories: { category: string; count: number }[];
  cuisine_affinity: { cuisine: string; count: number }[];
  recommendation_history: {
    id: string;
    created_at: string;
    source: string;
    score: number;
    item: { id: string; name: string; image_url: string; price: number };
    feedback: "up" | "down" | "chosen" | null;
  }[];
};

const WEIGHTS = [
  { k: "Taste (Food DNA)", v: 35 },
  { k: "Budget fit", v: 25 },
  { k: "Open now", v: 20 },
  { k: "Nutrition", v: 20 },
];

const SOURCE_LABELS: Record<string, string> = { crave_ai: "Crave AI", home: "Home", discover: "24/7" };

function Row({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="border-b border-sand-100 py-3.5 last:border-0">
      <p className="mb-1.5 text-xs font-semibold text-ink-500">{title}</p>
      {children}
    </div>
  );
}

function Chips({ values, empty = "None", tone = "neutral" }: { values: string[]; empty?: string; tone?: "neutral" | "brand" | "danger" | "success" }) {
  if (!values.length) return <p className="text-sm text-ink-400">{empty}</p>;
  return (
    <div className="flex flex-wrap gap-1.5">
      {values.map((v) => (
        <Badge key={v} tone={tone} className="capitalize">
          {v}
        </Badge>
      ))}
    </div>
  );
}

export function DnaDashboard({ dna, onEdit }: { dna: FoodDna; onEdit: () => void }) {
  const insights = useQuery({ queryKey: ["food-dna-insights"], queryFn: () => api.get<Insights>("/api/food-dna/insights") });
  const ins = insights.data;

  // Affinity: stated cuisines form the baseline; behaviour (saves, choices, spend) adds weight.
  const behaviour = new Map((ins?.cuisine_affinity ?? []).map((c) => [c.cuisine, c.count]));
  const keysAll = Array.from(new Set([...dna.cuisines, ...behaviour.keys()]));
  const raw = keysAll.map((k) => ({ k, v: (dna.cuisines.includes(k) ? 2 : 0) + (behaviour.get(k) ?? 0) })).sort((a, b) => b.v - a.v);
  const max = Math.max(1, ...raw.map((r) => r.v));

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="mb-1 text-2xs font-semibold uppercase tracking-[0.14em] text-brand-600">Food DNA</p>
          <h1 className="font-display text-3xl font-extrabold sm:text-4xl">Your Food DNA</h1>
          <p className="mt-1.5 max-w-xl text-sm text-ink-500">
            Every recommendation is scored on taste (35%), budget fit (25%), availability (20%) and nutrition (20%). Diet and allergies are hard rules applied first.
          </p>
        </div>
        <Button onClick={onEdit} variant="dark">
          <Pencil className="size-4" /> Edit Food DNA
        </Button>
      </div>

      <div className="grid gap-5 lg:grid-cols-[1.1fr_1fr]">
        <Card className="p-5 sm:p-6">
          <SectionHeader title="Cuisine affinity" description="What you said you like, strengthened by what you save and choose." />
          {raw.length === 0 ? (
            <p className="text-sm text-ink-500">No cuisines yet. Edit your Food DNA to add some.</p>
          ) : (
            <ul className="space-y-3">
              {raw.slice(0, 7).map((r, i) => (
                <li key={r.k}>
                  <div className="mb-1 flex justify-between text-sm">
                    <span className="font-medium">{labelOf(CUISINES, r.k)}</span>
                    <span className="text-xs text-ink-500">{dna.cuisines.includes(r.k) ? "Stated" : "Learned"}{behaviour.get(r.k) ? ` · ${behaviour.get(r.k)} signals` : ""}</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-sand-100">
                    <motion.div className="h-full rounded-full bg-brand-500" initial={{ width: 0 }} animate={{ width: `${(r.v / max) * 100}%` }} transition={{ duration: 0.6, delay: i * 0.05, ease: "easeOut" }} />
                  </div>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-6 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {WEIGHTS.map((w) => (
              <div key={w.k} className="rounded-xl bg-sand-50 px-3 py-2">
                <p className="font-display text-lg font-bold">{w.v}%</p>
                <p className="text-2xs text-ink-500">{w.k}</p>
              </div>
            ))}
          </div>
        </Card>

        <Card className="px-5 py-2 sm:px-6">
          <Row title="Diet">
            <p className="text-sm font-semibold">{labelOf(DIETS, dna.diet_type)}</p>
          </Row>
          <Row title="Spice tolerance">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <SpiceMeter level={dna.spice_level} /> {SPICE_LEVELS[dna.spice_level - 1]?.label}
            </div>
          </Row>
          <Row title="Budget per meal">
            <p className="font-display text-lg font-bold tabular">
              {rupees(dna.budget_min)} – {rupees(dna.budget_max)}
            </p>
          </Row>
          <Row title="Allergies (always excluded)">
            <Chips values={dna.allergies.map((a) => labelOf(ALLERGENS, a))} tone="danger" />
          </Row>
          <Row title="Dislikes">
            <Chips values={dna.dislikes} />
          </Row>
          <Row title="Food types">
            <Chips values={dna.categories.map((c) => labelOf(CATEGORIES, c))} empty="Any" />
          </Row>
          <Row title="Meal times">
            <Chips values={dna.meal_slots.map((s) => labelOf(SLOTS, s))} empty="Any time" />
          </Row>
          <Row title="Nutrition priority">
            <Badge tone="success">{labelOf(PRIORITIES, dna.nutrition_priority)}</Badge>
          </Row>
        </Card>
      </div>

      <LearnedTaste />

      {insights.error ? (
        <ErrorState message={errorMessage(insights.error)} onRetry={() => insights.refetch()} />
      ) : (
        <div className="grid gap-5 lg:grid-cols-2">
          <Card className="p-5 sm:p-6">
            <SectionHeader title="Favourite dishes" description="From your saves and the dishes you chose." />
            {!ins ? (
              <div className="space-y-2">
                {[0, 1, 2].map((i) => (
                  <Skeleton key={i} className="h-14" />
                ))}
              </div>
            ) : ins.favourite_dishes.length === 0 ? (
              <EmptyState icon={<Heart className="size-6" />} title="No favourites yet" description="Save dishes you like and FoodVerse will learn from them." action={<ButtonLink href="/discover" size="sm">Discover dishes</ButtonLink>} />
            ) : (
              <ul className="grid gap-2 sm:grid-cols-2">
                {ins.favourite_dishes.map((f) => (
                  <li key={f.id} className="flex items-center gap-3 rounded-2xl border border-sand-200 p-2">
                    <FoodImage src={f.image_url} alt={f.name} className="size-12 shrink-0 rounded-xl" sizes="48px" />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold">{f.name}</p>
                      <p className="truncate text-xs text-ink-500">
                        {f.restaurant} · {rupees(f.price)}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {ins && ins.frequent_categories.length > 0 && (
              <div className="mt-5">
                <p className="mb-2 text-xs font-semibold text-ink-500">You most often go for</p>
                <div className="flex flex-wrap gap-1.5">
                  {ins.frequent_categories.map((c) => (
                    <Badge key={c.category} tone="brand">
                      {label(CATEGORY_LABELS, c.category)} · {c.count}
                    </Badge>
                  ))}
                </div>
              </div>
            )}
          </Card>

          <Card className="p-5 sm:p-6">
            <SectionHeader title="Recommendation history" description="Recent picks and how you responded. Feedback tunes future ranking." />
            {!ins ? (
              <div className="space-y-2">
                {[0, 1, 2, 3].map((i) => (
                  <Skeleton key={i} className="h-12" />
                ))}
              </div>
            ) : ins.recommendation_history.length === 0 ? (
              <EmptyState icon={<History className="size-6" />} title="No recommendations yet" description="Ask Crave AI for something and your history will show here." action={<ButtonLink href="/crave-ai" size="sm"><Sparkles className="size-4" /> Ask Crave AI</ButtonLink>} />
            ) : (
              <ul className="divide-y divide-sand-100">
                {ins.recommendation_history.map((h) => (
                  <li key={h.id} className="flex items-center gap-3 py-2.5">
                    <FoodImage src={h.item.image_url} alt={h.item.name} className="size-10 shrink-0 rounded-lg" sizes="40px" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold">{h.item.name}</p>
                      <p className="text-xs text-ink-500">
                        {SOURCE_LABELS[h.source] ?? h.source} · {dateLabel(h.created_at)} · {h.score}% match
                      </p>
                    </div>
                    <FeedbackBadge vote={h.feedback} />
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}

      <p className="flex items-start gap-2 text-xs text-ink-500">
        <ShieldAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />
        Food DNA is stored only to personalise this prototype. Allergen and nutrition data are estimates; always confirm with the kitchen.
      </p>
    </div>
  );
}

function FeedbackBadge({ vote }: { vote: Insights["recommendation_history"][number]["feedback"] }) {
  if (vote === "chosen") return <Badge tone="success">Chosen</Badge>;
  if (vote === "up")
    return (
      <Badge tone="brand">
        <ThumbsUp className="size-3" /> Liked
      </Badge>
    );
  if (vote === "down")
    return (
      <Badge>
        <ThumbsDown className="size-3" /> Not for me
      </Badge>
    );
  return <span className="text-2xs text-ink-400">No feedback</span>;
}

