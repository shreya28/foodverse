"use client";

import { AlertTriangle, CalendarDays, Info, PiggyBank, Plus, Settings2, Wallet } from "lucide-react";
import { useState } from "react";
import { FoodDetailModal } from "@/components/food/food-detail";
import { FoodGrid } from "@/components/food/food-grid";
import { CategoryDonut, DailySpendChart, HistoryChart } from "@/components/pocket/pocket-charts";
import { ExpenseList } from "@/components/pocket/expense-list";
import { ForecastCard } from "@/components/pocket/forecast-card";
import { BudgetModal, ExpenseModal } from "@/components/pocket/pocket-forms";
import { useAffordable, usePocketSummary } from "@/components/pocket/pocket-api";
import { Button } from "@/components/ui/button";
import { Card, CountUp, EmptyState, ErrorState, Progress, SectionHeader, Skeleton } from "@/components/ui/primitives";
import { errorMessage } from "@/lib/api";
import { cn, dateLabel, rupees } from "@/lib/format";
import type { Expense, PocketSnapshot } from "@/lib/types";

function Metric({ label, value, sub, tone }: { label: string; value: React.ReactNode; sub?: React.ReactNode; tone?: "danger" | "success" }) {
  return (
    <div className="rounded-2xl bg-sand-50 px-4 py-3">
      <p className="text-xs text-ink-500">{label}</p>
      <p className={cn("mt-0.5 font-display text-xl font-bold", tone === "danger" && "text-danger-600", tone === "success" && "text-success-700")}>{value}</p>
      {sub && <p className="text-2xs text-ink-500">{sub}</p>}
    </div>
  );
}

function Summary({ s, onEdit }: { s: PocketSnapshot; onEdit: () => void }) {
  const over = s.remaining_month < 0;
  const tone = s.used_pct >= 100 ? "danger" : s.used_pct >= s.alert_threshold_pct ? "warning" : "brand";
  return (
    <Card className="p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-ink-500">{s.month ? dateLabel(s.month, { month: "long", year: "numeric" }) : "This month"} · food spend</p>
          <p className="mt-1 font-display text-3xl font-extrabold sm:text-4xl">
            <CountUp value={s.spent_month} format={(n) => rupees(n)} />
            <span className="ml-2 text-base font-semibold text-ink-400">of {rupees(s.monthly_limit)}</span>
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={onEdit}>
          <Settings2 className="size-3.5" /> Edit budget
        </Button>
      </div>
      <Progress value={s.used_pct} tone={tone} className="mt-4 h-2.5" label={`${Math.round(s.used_pct)}% of monthly budget used`} />
      <p className="mt-1.5 text-xs text-ink-500">
        {Math.round(s.used_pct)}% used · alert at {s.alert_threshold_pct}%
      </p>
      <div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Metric label={over ? "Over budget by" : "Left this month"} value={rupees(Math.abs(s.remaining_month))} tone={over ? "danger" : "success"} sub={`${s.days_left} ${s.days_left === 1 ? "day" : "days"} left`} />
        <Metric label="Safe to spend per day" value={s.safe_daily_spend != null ? rupees(s.safe_daily_spend) : "—"} sub={`You average ${rupees(s.daily_average)}/day`} />
        <Metric
          label="Today"
          value={rupees(s.spent_today)}
          sub={s.daily_target != null ? (s.remaining_today != null && s.remaining_today < 0 ? `${rupees(-s.remaining_today)} over the ${rupees(s.daily_target)} target` : `${rupees(s.remaining_today)} left of ${rupees(s.daily_target)}`) : "No daily target set"}
          tone={s.remaining_today != null && s.remaining_today < 0 ? "danger" : undefined}
        />
        <Metric
          label="This week"
          value={rupees(s.spent_week)}
          sub={s.weekly_limit != null ? (s.remaining_week != null && s.remaining_week < 0 ? `${rupees(-s.remaining_week)} over the weekly limit` : `${rupees(s.remaining_week)} left of ${rupees(s.weekly_limit)}`) : "No weekly limit set"}
          tone={s.remaining_week != null && s.remaining_week < 0 ? "danger" : undefined}
        />
      </div>
    </Card>
  );
}

function Affordable({ onOpen }: { onOpen: (id: string) => void }) {
  const { data, isLoading, error, refetch } = useAffordable();
  return (
    <section>
      <SectionHeader
        eyebrow="Pocket × Crave AI"
        title="What you can afford right now"
        description={data?.cap != null ? `Dishes open now that fit within ${rupees(data.cap)}, based on what's left today.` : "Dishes open now, ranked for you. Set a budget to cap these by what you can spend."}
      />
      {error ? (
        <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />
      ) : data && data.items.length === 0 ? (
        <EmptyState icon={<PiggyBank className="size-6" />} title="Nothing fits right now" description="No open dishes fit what's left today. Check Last Call for discounted surplus food." />
      ) : (
        <FoodGrid items={data?.items} loading={isLoading} onOpen={onOpen} count={6} className="xl:grid-cols-3" />
      )}
    </section>
  );
}

export default function PocketPage() {
  const { data, isLoading, error, refetch } = usePocketSummary();
  const [budgetOpen, setBudgetOpen] = useState(false);
  const [expenseOpen, setExpenseOpen] = useState(false);
  const [editing, setEditing] = useState<Expense | null>(null);
  const [dish, setDish] = useState<string | null>(null);
  const s = data?.snapshot;

  const openExpense = (e: Expense | null) => {
    setEditing(e);
    setExpenseOpen(true);
  };

  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="mb-1 flex items-center gap-1.5 text-2xs font-semibold uppercase tracking-[0.14em] text-brand-600">
            <Wallet className="size-3.5" /> Swiggy Pocket
          </p>
          <h1 className="font-display text-3xl font-extrabold">Your food budget</h1>
          <p className="mt-1 text-sm text-ink-500">Every total is calculated from your logged expenses. Crave AI uses what&apos;s left to cap its picks.</p>
        </div>
        <Button onClick={() => openExpense(null)}>
          <Plus className="size-4" /> Add expense
        </Button>
      </header>

      {error ? (
        <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />
      ) : isLoading || !data || !s ? (
        <div className="space-y-4">
          <Skeleton className="h-64 rounded-[20px]" />
          <div className="grid gap-4 lg:grid-cols-3">
            <Skeleton className="h-72 rounded-[20px] lg:col-span-2" />
            <Skeleton className="h-72 rounded-[20px]" />
          </div>
        </div>
      ) : !s.has_budget ? (
        <EmptyState
          icon={<PiggyBank className="size-6" />}
          title="Set a monthly food budget"
          description={`You've spent ${rupees(s.spent_month)} on food this month. Add a budget and Pocket will warn you early and keep Crave AI's suggestions affordable.`}
          action={<Button onClick={() => setBudgetOpen(true)}>Set budget</Button>}
        />
      ) : (
        <>
          <Summary s={s} onEdit={() => setBudgetOpen(true)} />

          {s.alerts.length > 0 && (
            <div className="space-y-2">
              {s.alerts.map((a) => (
                <div
                  key={a.title}
                  role={a.level === "danger" ? "alert" : "status"}
                  className={cn("flex items-start gap-3 rounded-2xl px-4 py-3 text-sm", a.level === "danger" ? "bg-danger-50 text-danger-600" : a.level === "warning" ? "bg-warning-50 text-warning-600" : "bg-info-50 text-info-600")}
                >
                  {a.level === "info" ? <Info className="mt-0.5 size-4 shrink-0" /> : <AlertTriangle className="mt-0.5 size-4 shrink-0" />}
                  <p>
                    <span className="font-semibold">{a.title}.</span> {a.message}
                  </p>
                </div>
              ))}
            </div>
          )}

          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="p-5 lg:col-span-2">
              <SectionHeader title="Daily spend" description="This month, day by day" className="mb-3" />
              <DailySpendChart daily={data.daily} target={s.daily_target} />
            </Card>
            <Card className="p-5">
              <SectionHeader title="Where it goes" description="By category, this month" className="mb-3" />
              {data.categories.length ? <CategoryDonut categories={data.categories} /> : <p className="py-10 text-center text-sm text-ink-500">No spending logged this month yet.</p>}
            </Card>
          </div>

          {s.has_budget && <ForecastCard />}

          <Card className="p-5">
            <SectionHeader title="Last six months" description="Spend against each month's budget" className="mb-3" action={<CalendarDays className="size-4 text-ink-400" aria-hidden />} />
            <HistoryChart history={data.history} />
          </Card>
        </>
      )}

      <Affordable onOpen={setDish} />

      <section>
        <SectionHeader title="Expenses" description="Tap an expense to edit or delete it." />
        <ExpenseList onEdit={(e) => openExpense(e)} onAdd={() => openExpense(null)} />
      </section>

      <BudgetModal open={budgetOpen} onOpenChange={setBudgetOpen} snapshot={s} />
      <ExpenseModal open={expenseOpen} onOpenChange={setExpenseOpen} expense={editing} />
      <FoodDetailModal id={dish} onClose={() => setDish(null)} />
    </div>
  );
}
