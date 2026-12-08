"use client";

import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CATEGORY_LABELS, dateLabel, rupees } from "@/lib/format";
import type { ExpenseCategory } from "@/lib/types";
import { CATEGORY_COLORS, type PocketSummary } from "./pocket-api";

function TipBox({ title, rows }: { title: string; rows: { label: string; value: string; color?: string }[] }) {
  return (
    <div className="rounded-xl border border-sand-200 bg-white px-3 py-2 text-xs shadow-lift">
      <p className="mb-1 font-semibold text-ink-900">{title}</p>
      {rows.map((r) => (
        <p key={r.label} className="flex items-center gap-1.5 text-ink-600">
          {r.color && <span className="size-2 rounded-full" style={{ background: r.color }} aria-hidden />}
          {r.label}: <span className="font-semibold tabular text-ink-900">{r.value}</span>
        </p>
      ))}
    </div>
  );
}

const axis = { fontSize: 11, fill: "#737780" };

type TipProps<T> = { active?: boolean; payload?: readonly { payload?: T }[] };

export function DailySpendChart({ daily, target }: { daily: PocketSummary["daily"]; target: number | null }) {
  const total = daily.reduce((s, d) => s + d.amount, 0);
  const busiest = daily.reduce((a, d) => (d.amount > a.amount ? d : a), daily[0] ?? { date: "", amount: 0, cumulative: 0 });
  return (
    <figure>
      <div className="h-56" role="img" aria-label={`Daily food spend this month. Total ${rupees(total)}.${busiest?.date ? ` Highest day ${dateLabel(busiest.date)} at ${rupees(busiest.amount)}.` : ""}${target ? ` Daily target ${rupees(target)}.` : ""}`}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={daily} margin={{ top: 8, right: 4, left: -12, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke="#f0e7df" />
            <XAxis dataKey="date" tickFormatter={(d: string) => String(Number(d.slice(8, 10)))} tick={axis} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={10} />
            <YAxis tick={axis} tickLine={false} axisLine={false} tickFormatter={(v: number) => `₹${v}`} width={52} />
            <Tooltip
              cursor={{ fill: "#fff0e4" }}
              content={({ active, payload }: TipProps<PocketSummary["daily"][number]>) =>
                active && payload?.[0]?.payload ? (
                  <TipBox
                    title={dateLabel(payload[0].payload!.date, { weekday: "short", day: "numeric", month: "short" })}
                    rows={[
                      { label: "Spent", value: rupees(payload[0].payload!.amount), color: "#fc8019" },
                      { label: "Month so far", value: rupees(payload[0].payload!.cumulative) },
                    ]}
                  />
                ) : null
              }
            />
            {target != null && <ReferenceLine y={target} stroke="#16845b" strokeDasharray="4 4" label={{ value: `Target ${rupees(target)}`, position: "insideTopRight", fontSize: 11, fill: "#16845b" }} />}
            <Bar dataKey="amount" radius={[6, 6, 0, 0]} maxBarSize={22} isAnimationActive>
              {daily.map((d) => (
                <Cell key={d.date} fill={target != null && d.amount > target ? "#e96920" : "#fc8019"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      {target != null && (
        <figcaption className="mt-2 flex flex-wrap gap-4 text-2xs text-ink-500">
          <span className="flex items-center gap-1.5">
            <span className="size-2 rounded-sm bg-brand-500" /> Within target
          </span>
          <span className="flex items-center gap-1.5">
            <span className="size-2 rounded-sm bg-brand-600" /> Over target
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-0 w-3 border-t-2 border-dashed border-success-600" /> Daily target
          </span>
        </figcaption>
      )}
    </figure>
  );
}

export function CategoryDonut({ categories }: { categories: PocketSummary["categories"] }) {
  const total = categories.reduce((s, c) => s + c.amount, 0);
  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row lg:flex-col xl:flex-row">
      <div className="relative size-44 shrink-0" role="img" aria-label={`Spending by category: ${categories.map((c) => `${CATEGORY_LABELS[c.category]} ${rupees(c.amount)}`).join(", ")}`}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={categories} dataKey="amount" nameKey="category" innerRadius="64%" outerRadius="100%" paddingAngle={2} stroke="none">
              {categories.map((c) => (
                <Cell key={c.category} fill={CATEGORY_COLORS[c.category]} />
              ))}
            </Pie>
            <Tooltip
              content={({ active, payload }: TipProps<PocketSummary["categories"][number]>) =>
                active && payload?.[0]?.payload ? (
                  <TipBox
                    title={CATEGORY_LABELS[payload[0].payload!.category]}
                    rows={[
                      { label: "Spent", value: rupees(payload[0].payload!.amount), color: CATEGORY_COLORS[payload[0].payload!.category] },
                      { label: "Share", value: `${Math.round((payload[0].payload!.amount / Math.max(total, 1)) * 100)}%` },
                    ]}
                  />
                ) : null
              }
            />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
          <div>
            <p className="font-display text-lg font-bold tabular">{rupees(total)}</p>
            <p className="text-2xs text-ink-500">this month</p>
          </div>
        </div>
      </div>
      <ul className="w-full space-y-1.5 text-sm">
        {categories.map((c) => (
          <li key={c.category} className="flex items-center gap-2">
            <span className="size-2.5 shrink-0 rounded-full" style={{ background: CATEGORY_COLORS[c.category as ExpenseCategory] }} aria-hidden />
            <span className="flex-1 truncate text-ink-700">{CATEGORY_LABELS[c.category]}</span>
            <span className="text-xs text-ink-400 tabular">{Math.round((c.amount / Math.max(total, 1)) * 100)}%</span>
            <span className="w-16 text-right font-semibold tabular">{rupees(c.amount)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function HistoryChart({ history }: { history: PocketSummary["history"] }) {
  const data = history.map((h) => ({ ...h, label: dateLabel(h.month, { month: "short" }) }));
  return (
    <div className="h-52" role="img" aria-label={`Food spend over the last ${history.length} months: ${data.map((d) => `${d.label} ${rupees(d.spent)}${d.budget ? ` of ${rupees(d.budget)}` : ""}`).join(", ")}`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 4, left: -12, bottom: 0 }} barGap={4}>
          <CartesianGrid vertical={false} stroke="#f0e7df" />
          <XAxis dataKey="label" tick={axis} tickLine={false} axisLine={false} />
          <YAxis tick={axis} tickLine={false} axisLine={false} tickFormatter={(v: number) => (v >= 1000 ? `₹${(v / 1000).toFixed(v % 1000 ? 1 : 0)}k` : `₹${v}`)} width={52} />
          <Tooltip
            cursor={{ fill: "#fff0e4" }}
            content={({ active, payload }: TipProps<(typeof data)[number]>) =>
              active && payload?.[0]?.payload ? (
                <TipBox
                  title={dateLabel(payload[0].payload!.month, { month: "long", year: "numeric" })}
                  rows={[
                    { label: "Spent", value: rupees(payload[0].payload!.spent), color: "#fc8019" },
                    { label: "Budget", value: payload[0].payload!.budget != null ? rupees(payload[0].payload!.budget) : "Not set", color: "#f0e7df" },
                  ]}
                />
              ) : null
            }
          />
          <Bar dataKey="budget" fill="#f0e7df" radius={[6, 6, 0, 0]} maxBarSize={26} name="Budget" />
          <Bar dataKey="spent" radius={[6, 6, 0, 0]} maxBarSize={26} name="Spent">
            {data.map((d) => (
              <Cell key={d.month} fill={d.budget != null && d.spent > d.budget ? "#c25214" : "#fc8019"} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
