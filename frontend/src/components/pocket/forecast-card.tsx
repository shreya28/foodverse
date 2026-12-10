"use client";

import { TrendingUp } from "lucide-react";
import { Badge, Card, Progress, SectionHeader, Skeleton } from "@/components/ui/primitives";
import { dateLabel, rupees } from "@/lib/format";
import { useBudgetForecast } from "@/lib/intelligence";

/** Month-end projection from the student's own Pocket records, explained line by line. */
export function ForecastCard() {
  const { data, isLoading, error } = useBudgetForecast();
  if (isLoading) return <Skeleton className="h-48" />;
  if (error || !data) return null;
  const pct = data.budget ? Math.min(100, (data.projected_month_total / data.budget) * 100) : null;
  const tone = data.likely_to_exceed ? "danger" : pct != null && pct > 85 ? "warning" : "success";
  return (
    <Card className="p-5">
      <SectionHeader
        title="Month-end forecast"
        description="Where your spending is heading if it continues like this."
        className="mb-3"
        action={<TrendingUp className="size-4 text-ink-400" aria-hidden />}
      />
      <div className="flex flex-wrap items-end gap-x-6 gap-y-2">
        <div>
          <p className="text-2xs text-ink-500">Projected this month</p>
          <p className="font-display text-2xl font-bold tabular">{rupees(data.projected_month_total)}</p>
        </div>
        {data.budget != null && (
          <div>
            <p className="text-2xs text-ink-500">Budget</p>
            <p className="font-display text-lg font-semibold tabular">{rupees(data.budget)}</p>
          </div>
        )}
        {data.probability_over_budget != null && (
          <Badge tone={tone === "success" ? "success" : tone === "warning" ? "warning" : "danger"}>
            {data.probability_over_budget >= 0.95 ? "Very likely to go over" : data.probability_over_budget <= 0.05 ? "Very likely to stay within" : `About ${Math.round(data.probability_over_budget * 100)}% chance of going over`}
          </Badge>
        )}
      </div>
      {pct != null && <Progress className="mt-3" value={pct} tone={tone} label="Projected spend against budget" />}
      <ul className="mt-4 space-y-1.5 text-sm text-ink-700">
        {data.explanation.map((l) => (
          <li key={l}>{l}</li>
        ))}
      </ul>
      {data.unusual_days.length > 0 && (
        <p className="mt-3 rounded-xl bg-warning-50 px-3 py-2 text-sm text-warning-600">
          Unusual spending on {data.unusual_days.map((d) => `${dateLabel(d.date)} (${rupees(d.amount)})`).join(", ")}, compared with a typical {rupees(data.unusual_days[0].typical)} day.
        </p>
      )}
      <p className="mt-3 text-2xs text-ink-500">
        Calculated from your own records, not by an AI model. The blend weights were fitted on {data.model.fitted_on}
        {data.model.version ? ` (model ${data.model.version})` : ""}.
      </p>
    </Card>
  );
}
