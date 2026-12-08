"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { AlertTriangle } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { CATEGORY_LABELS, rupees } from "@/lib/format";
import type { Expense, PocketSnapshot } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { Field, Input, Select } from "@/components/ui/primitives";
import { CATEGORIES, useDeleteExpense, useSaveBudget, useSaveExpense } from "./pocket-api";

const money = (required: boolean, max: number) =>
  z
    .string()
    .trim()
    .refine((v) => (required ? v !== "" : true), "This is required.")
    .refine((v) => v === "" || /^\d+(\.\d{1,2})?$/.test(v), "Enter an amount in rupees, e.g. 120 or 120.50.")
    .refine((v) => v === "" || (Number(v) > 0 && Number(v) <= max), `Enter an amount between ₹1 and ${rupees(max)}.`);

const toNum = (v: string) => (v.trim() === "" ? null : Number(v));

/* ------------------------------------------------------------------ Budget */

const budgetSchema = z
  .object({
    monthly_limit: money(true, 200000),
    weekly_limit: money(false, 100000),
    daily_target: money(false, 20000),
    alert_threshold_pct: z.string().refine((v) => /^\d+$/.test(v) && Number(v) >= 50 && Number(v) <= 100, "Choose a value between 50% and 100%."),
  })
  .refine((v) => !v.weekly_limit || Number(v.weekly_limit) <= Number(v.monthly_limit), { path: ["weekly_limit"], message: "The weekly limit cannot be more than the monthly budget." })
  .refine((v) => !v.daily_target || Number(v.daily_target) <= Number(v.monthly_limit), { path: ["daily_target"], message: "The daily target cannot be more than the monthly budget." });

type BudgetForm = z.infer<typeof budgetSchema>;

export function BudgetModal({ open, onOpenChange, snapshot }: { open: boolean; onOpenChange: (o: boolean) => void; snapshot?: PocketSnapshot }) {
  return (
    <Modal open={open} onOpenChange={onOpenChange} title={snapshot?.has_budget ? "Edit this month's budget" : "Set a food budget"} description="Pocket uses this to keep recommendations within what you can spend." size="sm">
      {open && <BudgetFormBody snapshot={snapshot} onDone={() => onOpenChange(false)} />}
    </Modal>
  );
}

function BudgetFormBody({ snapshot, onDone }: { snapshot?: PocketSnapshot; onDone: () => void }) {
  const save = useSaveBudget(onDone);
  const s = snapshot;
  const form = useForm<BudgetForm>({
    resolver: zodResolver(budgetSchema),
    defaultValues: {
      monthly_limit: s?.has_budget ? String(s.monthly_limit) : "4000",
      weekly_limit: s?.weekly_limit != null ? String(s.weekly_limit) : "",
      daily_target: s?.daily_target != null ? String(s.daily_target) : "",
      alert_threshold_pct: String(s?.alert_threshold_pct ?? 80),
    },
  });
  const e = form.formState.errors;
  const onSubmit = form.handleSubmit((v) =>
    save.mutate({ monthly_limit: Number(v.monthly_limit), weekly_limit: toNum(v.weekly_limit), daily_target: toNum(v.daily_target), alert_threshold_pct: Number(v.alert_threshold_pct) }),
  );
  return (
    <form onSubmit={onSubmit} className="space-y-4 p-6" noValidate>
      <Field label="Monthly food budget (₹)" htmlFor="monthly_limit" error={e.monthly_limit?.message}>
        <Input id="monthly_limit" inputMode="decimal" invalid={!!e.monthly_limit} {...form.register("monthly_limit")} />
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Weekly limit (₹)" htmlFor="weekly_limit" error={e.weekly_limit?.message} hint="Optional">
          <Input id="weekly_limit" inputMode="decimal" invalid={!!e.weekly_limit} {...form.register("weekly_limit")} />
        </Field>
        <Field label="Daily target (₹)" htmlFor="daily_target" error={e.daily_target?.message} hint="Optional">
          <Input id="daily_target" inputMode="decimal" invalid={!!e.daily_target} {...form.register("daily_target")} />
        </Field>
      </div>
      <Field label="Warn me at" htmlFor="alert_threshold_pct" error={e.alert_threshold_pct?.message}>
        <Select id="alert_threshold_pct" {...form.register("alert_threshold_pct")}>
          {[50, 60, 70, 75, 80, 85, 90, 95, 100].map((p) => (
            <option key={p} value={p}>
              {p}% of my monthly budget
            </option>
          ))}
        </Select>
      </Field>
      <div className="flex justify-end gap-2 pt-2">
        <Button variant="ghost" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" loading={save.isPending}>
          Save budget
        </Button>
      </div>
    </form>
  );
}

/* ------------------------------------------------------------------ Expense */

const expenseSchema = z.object({
  amount: money(true, 50000),
  category: z.enum(["meals", "snacks", "beverages", "late_night", "groceries", "dining_out", "last_call", "experiences"]),
  note: z.string().trim().max(200, "Keep the note under 200 characters."),
  spent_at: z
    .string()
    .min(1, "Pick when you spent it.")
    .refine((v) => new Date(v).getTime() <= Date.now() + 60_000, "That's in the future."),
});
type ExpenseForm = z.infer<typeof expenseSchema>;

/** Current IST time as a datetime-local value. */
function nowLocal() {
  const ist = new Date(Date.now() + 5.5 * 3600_000);
  return ist.toISOString().slice(0, 16);
}

export function ExpenseModal({ open, onOpenChange, expense }: { open: boolean; onOpenChange: (o: boolean) => void; expense: Expense | null }) {
  return (
    <Modal open={open} onOpenChange={onOpenChange} title={expense ? "Edit expense" : "Add an expense"} description={expense ? undefined : "Log food spending that FoodVerse didn't record for you."} size="sm">
      {open && <ExpenseFormBody expense={expense} onDone={() => onOpenChange(false)} />}
    </Modal>
  );
}

function ExpenseFormBody({ expense, onDone }: { expense: Expense | null; onDone: () => void }) {
  const save = useSaveExpense(onDone);
  const del = useDeleteExpense(onDone);
  const [confirming, setConfirming] = useState(false);
  const form = useForm<ExpenseForm>({
    resolver: zodResolver(expenseSchema),
    defaultValues: {
      amount: expense ? String(expense.amount) : "",
      category: expense?.category ?? "meals",
      note: expense?.note ?? "",
      spent_at: expense ? expense.spent_at.slice(0, 16) : nowLocal(),
    },
  });
  const e = form.formState.errors;
  const onSubmit = form.handleSubmit((v) => save.mutate({ id: expense?.id, body: { amount: Number(v.amount), category: v.category, note: v.note, spent_at: v.spent_at } }));

  if (confirming && expense)
    return (
      <div className="space-y-4 p-6">
        <div className="flex items-start gap-3 rounded-xl bg-danger-50 p-4 text-sm text-danger-600">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <p>
            Delete the {rupees(expense.amount)} {CATEGORY_LABELS[expense.category]?.toLowerCase()} expense{expense.note ? ` “${expense.note}”` : ""}? This can&apos;t be undone and your
            Pocket totals will change.
          </p>
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setConfirming(false)}>
            Keep it
          </Button>
          <Button variant="danger" loading={del.isPending} onClick={() => del.mutate(expense.id)}>
            Delete expense
          </Button>
        </div>
      </div>
    );

  return (
    <form onSubmit={onSubmit} className="space-y-4 p-6" noValidate>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Amount (₹)" htmlFor="amount" error={e.amount?.message}>
          <Input id="amount" inputMode="decimal" autoFocus invalid={!!e.amount} {...form.register("amount")} />
        </Field>
        <Field label="Category" htmlFor="category" error={e.category?.message}>
          <Select id="category" {...form.register("category")}>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {CATEGORY_LABELS[c]}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <Field label="Note" htmlFor="note" error={e.note?.message} hint="Optional, e.g. “Filter coffee at Java canteen”">
        <Input id="note" maxLength={200} invalid={!!e.note} {...form.register("note")} />
      </Field>
      <Field label="When (campus time)" htmlFor="spent_at" error={e.spent_at?.message}>
        <Input id="spent_at" type="datetime-local" invalid={!!e.spent_at} {...form.register("spent_at")} />
      </Field>
      <div className="flex items-center gap-2 pt-2">
        {expense && (
          <Button variant="danger" size="sm" onClick={() => setConfirming(true)}>
            Delete
          </Button>
        )}
        <Button variant="ghost" className="ml-auto" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" loading={save.isPending}>
          {expense ? "Save changes" : "Add expense"}
        </Button>
      </div>
    </form>
  );
}
