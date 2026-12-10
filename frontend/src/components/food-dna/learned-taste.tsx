"use client";

import { Brain } from "lucide-react";
import { Badge, Card, SectionHeader, Skeleton } from "@/components/ui/primitives";
import { label, CUISINE_LABELS } from "@/lib/format";
import { useLearnedTaste } from "@/lib/intelligence";

const FACTORS = [
  { key: "content_match", label: "Like what you enjoy" },
  { key: "similar_students", label: "Students like you" },
  { key: "popularity", label: "Popular" },
] as const;

/** What the approved recommendation model has learned, shown as factors (never raw scores). */
export function LearnedTaste() {
  const { data, isLoading, error } = useLearnedTaste();
  if (isLoading) return <Skeleton className="h-40" />;
  if (error || !data) return null;
  const learned = data.model.version !== "rules-v1";
  return (
    <Card className="p-5 sm:p-6">
      <SectionHeader
        title="What FoodVerse has learned"
        description={
          !learned
            ? "Recommendations use your Food DNA rules. Learned personalisation starts once an administrator approves a model."
            : data.model.cold_start
              ? "You're new, so picks lean on your Food DNA. They get more personal as you save and choose dishes."
              : `Based on ${data.model.history_items} dishes you've interacted with.`
        }
        action={<Brain className="size-4 text-ink-400" aria-hidden />}
      />
      <ul className="space-y-3">
        {data.items.slice(0, 5).map((it) => (
          <li key={it.id} className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold">{it.name}</p>
              <p className="text-2xs text-ink-500">{label(CUISINE_LABELS, it.cuisine)}</p>
            </div>
            {it.ml_factors && (
              <div className="flex flex-wrap gap-1">
                {FACTORS.filter((f) => (it.ml_factors?.[f.key] ?? 0) >= 0.6).map((f) => (
                  <Badge key={f.key} tone="brand">
                    {f.label}
                  </Badge>
                ))}
              </div>
            )}
          </li>
        ))}
      </ul>
      {learned && <p className="mt-3 text-2xs text-ink-500">Model {data.model.version}. Evaluated on simulated students before approval; diet and allergy rules always apply first.</p>}
    </Card>
  );
}
