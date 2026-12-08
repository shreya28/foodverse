"use client";

import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { DISH_COLORS, type CompareItem } from "./nutrilens-api";

const MACROS = [
  { key: "protein_g", label: "Protein" },
  { key: "carbs_g", label: "Carbs" },
  { key: "fat_g", label: "Fat" },
  { key: "fibre_g", label: "Fibre" },
] as const;

type Row = { macro: string } & Record<string, number | string>;

export function MacroChart({ items }: { items: CompareItem[] }) {
  const data: Row[] = MACROS.map((m) => {
    const row: Row = { macro: m.label };
    items.forEach((it) => (row[it.id] = it.nutrition?.[m.key] ?? 0));
    return row;
  });
  const summary = items.map((it) => `${it.name}: ${MACROS.map((m) => `${m.label} ${it.nutrition?.[m.key] ?? 0} g`).join(", ")}`).join(". ");

  return (
    <div className="h-72" role="img" aria-label={`Macronutrients in grams per serving (estimated). ${summary}`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 4, left: -16, bottom: 0 }} barGap={3}>
          <CartesianGrid vertical={false} stroke="#f0e7df" />
          <XAxis dataKey="macro" tick={{ fontSize: 12, fill: "#737780" }} tickLine={false} axisLine={false} />
          <YAxis tick={{ fontSize: 11, fill: "#737780" }} tickLine={false} axisLine={false} unit=" g" width={52} />
          <Tooltip
            cursor={{ fill: "#fff0e4" }}
            content={({ active, payload, label }) =>
              active && payload?.length ? (
                <div className="rounded-xl border border-sand-200 bg-white px-3 py-2 text-xs shadow-lift">
                  <p className="mb-1 font-semibold">{label} (estimated)</p>
                  {payload.map((p) => {
                    const it = items.find((i) => i.id === p.dataKey);
                    return (
                      <p key={String(p.dataKey)} className="flex items-center gap-1.5 text-ink-600">
                        <span className="size-2 rounded-full" style={{ background: p.color }} aria-hidden />
                        {it?.name}: <span className="font-semibold tabular text-ink-900">{String(p.value)} g</span>
                      </p>
                    );
                  })}
                </div>
              ) : null
            }
          />
          <Legend formatter={(value: string) => <span className="text-xs text-ink-700">{items.find((i) => i.id === value)?.name ?? value}</span>} iconType="circle" iconSize={8} />
          {items.map((it, i) => (
            <Bar key={it.id} dataKey={it.id} name={it.id} fill={DISH_COLORS[i % DISH_COLORS.length]} radius={[5, 5, 0, 0]} maxBarSize={28} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
