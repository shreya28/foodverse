"use client";

import { motion } from "framer-motion";
import { AlertTriangle, Award, Info, X } from "lucide-react";
import { cn, rupees } from "@/lib/format";
import { Badge, Card } from "@/components/ui/primitives";
import { DietMark, FoodImage } from "@/components/food/bits";
import { MacroChart } from "./macro-chart";
import { DISH_COLORS, PRIORITY_LABELS, WINNER_LABELS, type CompareItem, type CompareResult, type WinnerKey } from "./nutrilens-api";

type Row = { label: string; unit?: string; get: (i: CompareItem) => number; fmt?: (n: number) => string; winner?: WinnerKey; ref?: keyof CompareResult["reference"]; hint?: string };

const ROWS: Row[] = [
  { label: "Calories", unit: "kcal", get: (i) => i.nutrition!.calories, fmt: (n) => String(Math.round(n)), winner: "lowest_calories", ref: "calories" },
  { label: "Protein", unit: "g", get: (i) => i.nutrition!.protein_g, winner: "highest_protein", ref: "protein_g" },
  { label: "Carbs", unit: "g", get: (i) => i.nutrition!.carbs_g, ref: "carbs_g" },
  { label: "Fat", unit: "g", get: (i) => i.nutrition!.fat_g, winner: "lowest_fat", ref: "fat_g" },
  { label: "Fibre", unit: "g", get: (i) => i.nutrition!.fibre_g, winner: "highest_fibre", ref: "fibre_g" },
  { label: "Protein per 100 kcal", unit: "g", get: (i) => i.protein_per_100kcal, hint: "Higher means more protein for the same calories." },
  { label: "Cost per 10 g protein", get: (i) => i.rupees_per_10g_protein, fmt: (n) => rupees(n, true), winner: "best_value_protein", hint: "Lower means cheaper protein." },
  { label: "Price", get: (i) => i.price, fmt: (n) => rupees(n) },
];

export function CompareView({ data, onRemove }: { data: CompareResult; onRemove: (id: string) => void }) {
  const { items, winners, reference } = data;
  const isWin = (k: WinnerKey | undefined, id: string) => !!k && winners[k]?.includes(id) && new Set(items.map((i) => i.id)).size > 1;
  const best = winners.best_for_you?.[0];
  const bestItem = items.find((i) => i.id === best);

  return (
    <div className="space-y-5">
      {bestItem && (
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, ease: "easeOut" }} className="flex items-start gap-3 rounded-2xl border border-brand-200 bg-brand-50 p-4">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-500 text-white">
            <Award className="size-5" />
          </span>
          <div className="text-sm">
            <p className="font-bold">
              {bestItem.name} fits you best <span className="font-normal text-ink-600">({bestItem.fit_score}/100)</span>
            </p>
            <p className="text-ink-600">Scored for your Food DNA priority: {PRIORITY_LABELS[data.priority]}. Dishes that clash with your diet or allergies are ranked last.</p>
          </div>
        </motion.div>
      )}

      {/* Dish header cards */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 [&>*]:min-w-0">
        {items.map((it, idx) => (
          <Card key={it.id} className="relative overflow-hidden">
            <span className="absolute inset-x-0 top-0 z-[1] h-1" style={{ background: DISH_COLORS[idx % DISH_COLORS.length] }} aria-hidden />
            <FoodImage src={it.image_url} alt={it.name} className="aspect-[16/10] w-full" sizes="(max-width: 1024px) 50vw, 25vw" />
            <button type="button" onClick={() => onRemove(it.id)} className="absolute right-2 top-3 z-[2] grid size-8 place-items-center rounded-full bg-white/95 shadow-soft hover:bg-white" aria-label={`Remove ${it.name} from comparison`}>
              <X className="size-4" />
            </button>
            <div className="space-y-1.5 p-3">
              <div className="flex items-center gap-1.5">
                <DietMark diet={it.diet} />
                <p className="truncate text-sm font-bold">{it.name}</p>
              </div>
              <p className="truncate text-xs text-ink-500">
                {it.restaurant.name} · {rupees(it.price)}
              </p>
              <div className="flex flex-wrap gap-1">
                <Badge tone={it.fit_score >= 70 ? "success" : it.fit_score >= 45 ? "brand" : "neutral"}>Fit {it.fit_score}/100</Badge>
                <Badge tone={it.nutrition?.source_type === "verified" ? "success" : "neutral"}>{it.nutrition?.source_type === "verified" ? "Verified" : "Estimate"}</Badge>
              </div>
              {it.constraint_warning && (
                <p className="flex items-start gap-1 text-xs font-medium text-danger-600">
                  <AlertTriangle className="mt-0.5 size-3.5 shrink-0" /> {it.constraint_warning}
                </p>
              )}
              {(Object.keys(WINNER_LABELS) as WinnerKey[])
                .filter((k) => k !== "best_for_you" && isWin(k, it.id))
                .slice(0, 2)
                .map((k) => (
                  <p key={k} className="text-2xs font-semibold text-success-700">
                    ✓ {WINNER_LABELS[k]}
                  </p>
                ))}
            </div>
          </Card>
        ))}
      </div>

      {/* Comparison table */}
      <Card className="overflow-x-auto">
        <table className="w-full min-w-[560px] text-sm">
          <caption className="sr-only">Nutrition comparison per serving. Values are estimates unless marked verified.</caption>
          <thead>
            <tr className="border-b border-sand-100 text-left">
              <th scope="col" className="px-4 py-3 text-xs font-semibold text-ink-500">
                Per serving
              </th>
              {items.map((it, idx) => (
                <th key={it.id} scope="col" className="px-3 py-3 text-xs font-semibold">
                  <span className="flex items-center gap-1.5">
                    <span className="size-2 shrink-0 rounded-full" style={{ background: DISH_COLORS[idx % DISH_COLORS.length] }} aria-hidden />
                    <span className="line-clamp-2">{it.name}</span>
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((r) => (
              <tr key={r.label} className="border-b border-sand-100 last:border-0">
                <th scope="row" className="px-4 py-3 text-left font-medium text-ink-700">
                  {r.label}
                  {r.hint && <span className="block text-2xs font-normal text-ink-400">{r.hint}</span>}
                </th>
                {items.map((it) => {
                  const v = r.get(it);
                  const win = isWin(r.winner, it.id);
                  const pct = r.ref ? Math.round((v / reference[r.ref]) * 100) : null;
                  return (
                    <td key={it.id} className="px-3 py-3 align-top">
                      <span className={cn("inline-flex items-center gap-1 rounded-lg px-1.5 py-0.5 font-display font-bold tabular", win && "bg-success-50 text-success-700")}>
                        {r.fmt ? r.fmt(v) : v}
                        {r.unit && <span className="text-2xs font-medium text-ink-500">{r.unit}</span>}
                        {win && <span className="sr-only">(best)</span>}
                      </span>
                      {pct != null && <span className="block text-2xs text-ink-400">{pct}% of a day</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
            <tr>
              <th scope="row" className="px-4 py-3 text-left font-medium text-ink-700">
                Contains
              </th>
              {items.map((it) => (
                <td key={it.id} className="px-3 py-3 text-xs text-ink-600">
                  {it.nutrition?.allergens.length ? it.nutrition.allergens.join(", ") : "No common allergens listed"}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </Card>

      <Card className="p-5">
        <h3 className="mb-1 text-sm font-bold">Macros side by side</h3>
        <p className="mb-3 text-xs text-ink-500">Grams per serving (estimates unless marked verified)</p>
        <MacroChart items={items} />
      </Card>

      <p className="flex items-start gap-2 rounded-2xl bg-sand-50 px-4 py-3 text-xs text-ink-600">
        <Info className="mt-0.5 size-4 shrink-0 text-ink-400" aria-hidden />
        <span>
          {data.disclaimer} “% of a day” uses a general adult reference ({reference.calories} kcal, {reference.protein_g} g protein, {reference.carbs_g} g carbs, {reference.fat_g} g fat,{" "}
          {reference.fibre_g} g fibre).
        </span>
      </p>
    </div>
  );
}
