"use client";

import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { PartyPopper } from "lucide-react";
import { useState } from "react";
import { ExperienceCard, ExperienceCardSkeleton, KIND_LABELS, OCCASION_LABELS } from "@/components/experiences/shared";
import { Button } from "@/components/ui/button";
import { Badge, Chip, EmptyState, ErrorState, Field, Input, SectionHeader, Select } from "@/components/ui/primitives";
import { api, errorMessage } from "@/lib/api";
import { CUISINE_LABELS, label } from "@/lib/format";
import type { Experience } from "@/lib/types";

const CUISINES = ["south_indian", "north_indian", "biryani", "italian", "street_food", "desserts"];
const container = { hidden: {}, show: { transition: { staggerChildren: 0.05 } } };
const child = { hidden: { opacity: 0, y: 12 }, show: { opacity: 1, y: 0, transition: { duration: 0.3, ease: "easeOut" as const } } };

export default function ExperiencesPage() {
  const [kind, setKind] = useState<Experience["kind"] | null>(null);
  const [occasion, setOccasion] = useState("");
  const [cuisine, setCuisine] = useState("");
  const [groupSize, setGroupSize] = useState("");
  const [budget, setBudget] = useState("");

  const gs = groupSize && Number(groupSize) >= 1 && Number(groupSize) <= 30 ? Number(groupSize) : null;
  const bp = budget && Number(budget) >= 50 && Number(budget) <= 20000 ? Number(budget) : null;

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["experiences", kind, occasion, cuisine, gs, bp],
    queryFn: () => api.get<{ experiences: Experience[]; total: number }>("/api/experiences", { kind, occasion, cuisine, group_size: gs, budget_pp: bp }),
  });
  const items = data?.experiences ?? [];
  const filtered = !!(kind || occasion || cuisine || gs || bp);
  const reset = () => {
    setKind(null);
    setOccasion("");
    setCuisine("");
    setGroupSize("");
    setBudget("");
  };

  return (
    <div className="space-y-8">
      <section className="hero-glow relative overflow-hidden rounded-[28px] border border-sand-200 bg-white px-5 py-8 shadow-soft sm:px-10">
        <div className="relative max-w-2xl">
          <div className="mb-3 flex flex-wrap gap-2">
            <Badge tone="brand">
              <PartyPopper className="size-3" /> Experiences
            </Badge>
            <Badge>Demo listings</Badge>
          </div>
          <h1 className="font-display text-3xl font-extrabold leading-tight sm:text-4xl">Plans worth leaving the hostel for.</h1>
          <p className="mt-2 text-[15px] text-ink-600">Group dinners, birthday tables, food trails and cooking sessions around campus, priced per person so splitting is simple.</p>
          <p className="mt-3 text-xs text-ink-500">Concept prototype: venues and prices are demo data. Bookings here are not sent to any venue.</p>
        </div>
      </section>

      <section aria-label="Filters" className="space-y-4">
        <div className="flex gap-2 overflow-x-auto pb-1 scrollbar-none" role="group" aria-label="Experience type">
          <Chip selected={kind === null} onClick={() => setKind(null)}>
            All
          </Chip>
          {(Object.keys(KIND_LABELS) as Experience["kind"][]).map((k) => (
            <Chip key={k} selected={kind === k} onClick={() => setKind(k)}>
              {KIND_LABELS[k]}
            </Chip>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Field label="Occasion" htmlFor="f-occasion">
            <Select id="f-occasion" value={occasion} onChange={(e) => setOccasion(e.target.value)}>
              <option value="">Any occasion</option>
              {Object.entries(OCCASION_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Cuisine" htmlFor="f-cuisine">
            <Select id="f-cuisine" value={cuisine} onChange={(e) => setCuisine(e.target.value)}>
              <option value="">Any cuisine</option>
              {CUISINES.map((c) => (
                <option key={c} value={c}>
                  {label(CUISINE_LABELS, c)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Group size" htmlFor="f-group" error={groupSize && !gs ? "1 to 30 people" : undefined}>
            <Input id="f-group" type="number" inputMode="numeric" min={1} max={30} placeholder="e.g. 6" value={groupSize} onChange={(e) => setGroupSize(e.target.value)} />
          </Field>
          <Field label="Budget per person (₹)" htmlFor="f-budget" error={budget && !bp ? "₹50 to ₹20,000" : undefined}>
            <Input id="f-budget" type="number" inputMode="numeric" min={50} step={50} placeholder="e.g. 500" value={budget} onChange={(e) => setBudget(e.target.value)} />
          </Field>
        </div>
      </section>

      <section>
        <SectionHeader
          title={data ? `${data.total} experience${data.total === 1 ? "" : "s"}` : "Experiences"}
          description={gs ? `Showing estimated totals for a group of ${gs}.` : "Add a group size to see estimated totals."}
          action={
            filtered ? (
              <Button variant="ghost" size="sm" onClick={reset}>
                Clear filters
              </Button>
            ) : undefined
          }
        />
        {error ? (
          <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />
        ) : isLoading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[0, 1, 2].map((i) => (
              <ExperienceCardSkeleton key={i} />
            ))}
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            icon={<PartyPopper className="size-6" />}
            title="Nothing matches those filters"
            description="Try a different group size or a higher budget per person."
            action={
              <Button variant="outline" onClick={reset}>
                Clear filters
              </Button>
            }
          />
        ) : (
          <motion.div key={`${kind}-${occasion}-${cuisine}-${gs}-${bp}`} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" variants={container} initial="hidden" animate="show">
            {items.map((e) => (
              <motion.div key={e.id} variants={child} className="h-full">
                <ExperienceCard e={e} groupSize={gs} />
              </motion.div>
            ))}
          </motion.div>
        )}
      </section>
    </div>
  );
}
