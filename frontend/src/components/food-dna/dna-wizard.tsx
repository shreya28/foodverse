"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ArrowLeft, ArrowRight, Check, Flame, Plus, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { cn, rupees } from "@/lib/format";
import { keys } from "@/lib/queries";
import type { FoodDna } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Badge, Card, Chip, Input, Progress, SelectTile } from "@/components/ui/primitives";
import { ALLERGENS, CATEGORIES, COMMON_DISLIKES, CUISINES, DIETS, labelOf, PRIORITIES, SLOTS, SPICE_LEVELS } from "./options";

const STEPS = [
  { title: "Which cuisines do you reach for?", hint: "Pick as many as you like. These lift matching dishes in every recommendation." },
  { title: "What kind of food do you usually want?", hint: "Choose the formats you actually order." },
  { title: "Any dietary preference?", hint: "This is a hard rule. Dishes that don't fit are never recommended." },
  { title: "Allergies and dislikes", hint: "Allergies are always excluded. Dislikes are skipped when we can tell." },
  { title: "How much spice can you handle?", hint: "Used to match flavour, not to filter." },
  { title: "Budget per meal and when you eat", hint: "Pocket also caps picks by what you have left today." },
  { title: "What matters most nutritionally?", hint: "Last step. Check your summary, then save." },
] as const;

function toggle<T>(list: T[], v: T) {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
}

export function DnaWizard({ initial, mode, onDone, onCancel }: { initial: FoodDna; mode: "onboarding" | "edit"; onDone: () => void; onCancel?: () => void }) {
  const [step, setStep] = useState(0);
  const [dir, setDir] = useState(1);
  const [dna, setDna] = useState<FoodDna>(initial);
  const [dislikeText, setDislikeText] = useState("");
  const reduce = useReducedMotion();
  const qc = useQueryClient();
  const set = <K extends keyof FoodDna>(k: K, v: FoodDna[K]) => setDna((d) => ({ ...d, [k]: v }));

  const save = useMutation({
    mutationFn: () => {
      const { updated_at: _u, ...body } = dna;
      void _u;
      return api.put<{ food_dna: FoodDna }>("/api/food-dna", { ...body, onboarding_completed: true });
    },
    onSuccess: (res) => {
      qc.setQueryData(["food-dna"], res.food_dna);
      qc.invalidateQueries({ queryKey: keys.me });
      qc.invalidateQueries({ predicate: (q) => ["dashboard", "food-dna-insights", "discover", "item"].includes(String(q.queryKey[0])) });
      toast.success(mode === "onboarding" ? "Food DNA saved" : "Food DNA updated", { description: "Recommendations now reflect your taste." });
      onDone();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const budgetError = dna.budget_max < dna.budget_min ? "Maximum must be at least the minimum." : dna.budget_max < 20 ? "Maximum must be at least ₹20." : null;
  const last = step === STEPS.length - 1;
  const go = (d: 1 | -1) => {
    setDir(d);
    setStep((s) => Math.min(STEPS.length - 1, Math.max(0, s + d)));
  };

  function addDislike(raw: string) {
    const v = raw.trim().toLowerCase().slice(0, 40);
    if (!v || dna.dislikes.includes(v)) return;
    if (dna.dislikes.length >= 12) return toast.error("You can add up to 12 dislikes.");
    set("dislikes", [...dna.dislikes, v]);
    setDislikeText("");
  }

  const variants = {
    enter: (d: number) => ({ opacity: 0, x: reduce ? 0 : d * 24 }),
    center: { opacity: 1, x: 0 },
    exit: (d: number) => ({ opacity: 0, x: reduce ? 0 : d * -24 }),
  };

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-6">
        <div className="mb-2 flex items-center justify-between text-xs font-semibold text-ink-500">
          <span>
            Step {step + 1} of {STEPS.length}
          </span>
          {mode === "onboarding" ? (
            <span className="text-brand-600">Food DNA setup</span>
          ) : (
            onCancel && (
              <button type="button" onClick={onCancel} className="text-ink-500 hover:text-ink-900">
                Cancel editing
              </button>
            )
          )}
        </div>
        <Progress value={((step + 1) / STEPS.length) * 100} label="Setup progress" />
      </div>

      <Card className="overflow-hidden p-5 sm:p-8">
        <AnimatePresence mode="wait" custom={dir} initial={false}>
          <motion.div key={step} custom={dir} variants={variants} initial="enter" animate="center" exit="exit" transition={{ duration: 0.25, ease: "easeOut" }}>
            <h1 className="font-display text-2xl font-extrabold sm:text-[28px]">{STEPS[step].title}</h1>
            <p className="mt-1.5 text-sm text-ink-500">{STEPS[step].hint}</p>

            <div className="mt-6">
              {step === 0 && (
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                  {CUISINES.map((c) => (
                    <SelectTile key={c.key} selected={dna.cuisines.includes(c.key)} onClick={() => set("cuisines", toggle(dna.cuisines, c.key))} title={c.label} icon={<span className="text-lg" aria-hidden>{c.emoji}</span>} />
                  ))}
                </div>
              )}

              {step === 1 && (
                <div className="grid gap-2.5 sm:grid-cols-2">
                  {CATEGORIES.map((c) => (
                    <SelectTile key={c.key} selected={dna.categories.includes(c.key)} onClick={() => set("categories", toggle(dna.categories, c.key))} title={c.label} description={c.description} />
                  ))}
                </div>
              )}

              {step === 2 && (
                <div role="radiogroup" aria-label="Diet type" className="grid gap-2.5 sm:grid-cols-2">
                  {DIETS.map((d) => (
                    <SelectTile key={d.key} role="radio" aria-checked={dna.diet_type === d.key} selected={dna.diet_type === d.key} onClick={() => set("diet_type", d.key)} title={d.label} description={d.description} />
                  ))}
                </div>
              )}

              {step === 3 && (
                <div className="space-y-6">
                  <fieldset>
                    <legend className="mb-2.5 text-sm font-bold">Allergies</legend>
                    <div className="flex flex-wrap gap-2">
                      {ALLERGENS.map((a) => (
                        <Chip key={a.key} selected={dna.allergies.includes(a.key)} onClick={() => set("allergies", toggle(dna.allergies, a.key))}>
                          {a.label}
                        </Chip>
                      ))}
                    </div>
                    <p className="mt-2 text-xs text-ink-500">Allergen data in this prototype is estimated. Always confirm with the restaurant.</p>
                  </fieldset>
                  <fieldset>
                    <legend className="mb-2.5 text-sm font-bold">Ingredients you dislike</legend>
                    <div className="flex flex-wrap gap-2">
                      {COMMON_DISLIKES.map((d) => (
                        <Chip key={d} selected={dna.dislikes.includes(d)} onClick={() => set("dislikes", toggle(dna.dislikes, d))} className="capitalize">
                          {d}
                        </Chip>
                      ))}
                      {dna.dislikes
                        .filter((d) => !COMMON_DISLIKES.includes(d))
                        .map((d) => (
                          <Chip key={d} selected onClick={() => set("dislikes", dna.dislikes.filter((x) => x !== d))} className="capitalize" aria-label={`Remove ${d}`}>
                            {d} <X className="size-3" aria-hidden />
                          </Chip>
                        ))}
                    </div>
                    <form
                      className="mt-3 flex gap-2"
                      onSubmit={(e) => {
                        e.preventDefault();
                        addDislike(dislikeText);
                      }}
                    >
                      <label htmlFor="dislike-input" className="sr-only">
                        Add another dislike
                      </label>
                      <Input id="dislike-input" value={dislikeText} onChange={(e) => setDislikeText(e.target.value)} placeholder="Add another, e.g. raw onion" maxLength={40} />
                      <Button type="submit" variant="outline" disabled={!dislikeText.trim()}>
                        <Plus className="size-4" /> Add
                      </Button>
                    </form>
                  </fieldset>
                </div>
              )}

              {step === 4 && (
                <div role="radiogroup" aria-label="Spice level" className="space-y-2.5">
                  {SPICE_LEVELS.map((s) => (
                    <SelectTile
                      key={s.level}
                      role="radio"
                      aria-checked={dna.spice_level === s.level}
                      selected={dna.spice_level === s.level}
                      onClick={() => set("spice_level", s.level)}
                      title={s.label}
                      description={s.description}
                      icon={
                        <span className="flex gap-px" aria-hidden>
                          {Array.from({ length: s.level }).map((_, i) => (
                            <Flame key={i} className="size-3 fill-current" />
                          ))}
                        </span>
                      }
                    />
                  ))}
                </div>
              )}

              {step === 5 && (
                <div className="space-y-6">
                  <fieldset>
                    <legend className="mb-2.5 text-sm font-bold">Usual spend per meal</legend>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label htmlFor="budget-min" className="mb-1.5 block text-xs font-semibold text-ink-700">
                          Minimum (₹)
                        </label>
                        <Input id="budget-min" type="number" inputMode="numeric" min={0} max={2000} step={10} value={dna.budget_min} onChange={(e) => set("budget_min", Math.max(0, Math.min(2000, Number(e.target.value) || 0)))} />
                      </div>
                      <div>
                        <label htmlFor="budget-max" className="mb-1.5 block text-xs font-semibold text-ink-700">
                          Maximum (₹)
                        </label>
                        <Input id="budget-max" type="number" inputMode="numeric" min={20} max={3000} step={10} value={dna.budget_max} invalid={!!budgetError} onChange={(e) => set("budget_max", Math.max(0, Math.min(3000, Number(e.target.value) || 0)))} />
                      </div>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {[
                        [40, 100],
                        [60, 180],
                        [100, 250],
                        [150, 400],
                      ].map(([a, b]) => (
                        <Chip key={`${a}-${b}`} selected={dna.budget_min === a && dna.budget_max === b} onClick={() => setDna((d) => ({ ...d, budget_min: a, budget_max: b }))}>
                          {rupees(a)} – {rupees(b)}
                        </Chip>
                      ))}
                    </div>
                    {budgetError && (
                      <p role="alert" className="mt-2 text-xs font-medium text-danger-600">
                        {budgetError}
                      </p>
                    )}
                  </fieldset>
                  <fieldset>
                    <legend className="mb-2.5 text-sm font-bold">When do you order?</legend>
                    <div className="grid gap-2.5 sm:grid-cols-2">
                      {SLOTS.map((s) => (
                        <SelectTile key={s.key} selected={dna.meal_slots.includes(s.key)} onClick={() => set("meal_slots", toggle(dna.meal_slots, s.key))} title={s.label} description={s.description} />
                      ))}
                    </div>
                  </fieldset>
                </div>
              )}

              {step === 6 && (
                <div className="space-y-6">
                  <div role="radiogroup" aria-label="Nutrition priority" className="grid gap-2.5 sm:grid-cols-2">
                    {PRIORITIES.map((p) => (
                      <SelectTile key={p.key} role="radio" aria-checked={dna.nutrition_priority === p.key} selected={dna.nutrition_priority === p.key} onClick={() => set("nutrition_priority", p.key)} title={p.label} description={p.description} />
                    ))}
                  </div>
                  <div className="rounded-2xl bg-sand-50 p-4">
                    <h2 className="mb-3 text-sm font-bold">Your summary</h2>
                    <dl className="grid gap-x-4 gap-y-2.5 text-sm sm:grid-cols-2">
                      <Summary label="Cuisines" value={dna.cuisines.map((c) => labelOf(CUISINES, c)).join(", ")} onEdit={() => setStep(0)} />
                      <Summary label="Food types" value={dna.categories.map((c) => labelOf(CATEGORIES, c)).join(", ")} onEdit={() => setStep(1)} />
                      <Summary label="Diet" value={labelOf(DIETS, dna.diet_type)} onEdit={() => setStep(2)} />
                      <Summary label="Allergies" value={dna.allergies.map((a) => labelOf(ALLERGENS, a)).join(", ") || "None"} onEdit={() => setStep(3)} />
                      <Summary label="Dislikes" value={dna.dislikes.join(", ") || "None"} onEdit={() => setStep(3)} />
                      <Summary label="Spice" value={`${dna.spice_level}/5 · ${SPICE_LEVELS[dna.spice_level - 1]?.label}`} onEdit={() => setStep(4)} />
                      <Summary label="Budget per meal" value={`${rupees(dna.budget_min)} – ${rupees(dna.budget_max)}`} onEdit={() => setStep(5)} />
                      <Summary label="Meal times" value={dna.meal_slots.map((s) => labelOf(SLOTS, s)).join(", ")} onEdit={() => setStep(5)} />
                    </dl>
                  </div>
                </div>
              )}
            </div>
          </motion.div>
        </AnimatePresence>

        <div className="mt-8 flex items-center gap-2 border-t border-sand-100 pt-5">
          <Button variant="ghost" onClick={() => go(-1)} disabled={step === 0}>
            <ArrowLeft className="size-4" /> Back
          </Button>
          {!last && (
            <Button variant="ghost" className="ml-auto text-ink-500" onClick={() => go(1)}>
              Skip
            </Button>
          )}
          {last ? (
            <Button className="ml-auto" onClick={() => save.mutate()} loading={save.isPending} disabled={!!budgetError}>
              <Check className="size-4" /> Save Food DNA
            </Button>
          ) : (
            <Button onClick={() => go(1)} disabled={step === 5 && !!budgetError}>
              Next <ArrowRight className="size-4" />
            </Button>
          )}
        </div>
      </Card>
      {mode === "onboarding" && <p className="mt-4 text-center text-xs text-ink-500">You can change any of this later from Food DNA.</p>}
    </div>
  );
}

function Summary({ label, value, onEdit }: { label: string; value: string; onEdit: () => void }) {
  return (
    <div className="flex items-start justify-between gap-2">
      <div className="min-w-0">
        <dt className="text-xs text-ink-500">{label}</dt>
        <dd className={cn("font-medium", !value && "text-ink-400")}>{value || <Badge>Not set</Badge>}</dd>
      </div>
      <button type="button" onClick={onEdit} className="shrink-0 text-xs font-semibold text-brand-600 hover:underline" aria-label={`Edit ${label}`}>
        Edit
      </button>
    </div>
  );
}
