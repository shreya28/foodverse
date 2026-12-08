"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { useDemoClock } from "@/lib/demo-clock";
import type { Expense, ExpenseCategory, FoodItem, PocketSnapshot } from "@/lib/types";

export interface PocketSummary {
  snapshot: PocketSnapshot;
  daily: { date: string; amount: number; cumulative: number }[];
  categories: { category: ExpenseCategory; amount: number; count: number }[];
  history: { month: string; spent: number; budget: number | null }[];
  recent: Expense[];
}

export interface ExpensePage {
  expenses: Expense[];
  total: number;
  page: number;
  page_size: number;
}

export interface BudgetInput {
  monthly_limit: number;
  weekly_limit: number | null;
  daily_target: number | null;
  alert_threshold_pct: number;
}

export interface ExpenseInput {
  amount: number;
  category: ExpenseCategory;
  note: string;
  spent_at: string;
}

export const CATEGORIES: ExpenseCategory[] = ["meals", "snacks", "beverages", "late_night", "groceries", "dining_out", "last_call", "experiences"];

/** Brand-led categorical palette (distinct, readable on white). */
export const CATEGORY_COLORS: Record<ExpenseCategory, string> = {
  meals: "#fc8019",
  snacks: "#ffbf8f",
  beverages: "#2f5fd0",
  late_night: "#202124",
  groceries: "#16845b",
  dining_out: "#c25214",
  last_call: "#b86e00",
  experiences: "#92959c",
};

export function usePocketSummary() {
  const { at } = useDemoClock();
  return useQuery({ queryKey: ["pocket", "summary", at], queryFn: () => api.get<PocketSummary>("/api/pocket/summary", { at }) });
}

export function useExpenses(params: { category: ExpenseCategory | null; q: string; page: number; pageSize: number }) {
  return useQuery({
    queryKey: ["pocket", "expenses", params],
    queryFn: () => api.get<ExpensePage>("/api/pocket/expenses", { category: params.category, q: params.q || null, page: params.page, page_size: params.pageSize }),
    placeholderData: (prev) => prev,
  });
}

export function useAffordable() {
  const { at } = useDemoClock();
  return useQuery({ queryKey: ["pocket", "affordable", at], queryFn: () => api.get<{ cap: number | null; items: FoodItem[] }>("/api/pocket/affordable", { at }) });
}

function useInvalidatePocket() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ predicate: (q) => ["pocket", "dashboard"].includes(String(q.queryKey[0])) });
}

export function useSaveBudget(onDone?: () => void) {
  const invalidate = useInvalidatePocket();
  return useMutation({
    mutationFn: (b: BudgetInput) => api.put("/api/pocket/budget", b),
    onSuccess: () => {
      toast.success("Budget updated");
      invalidate();
      onDone?.();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
}

export function useSaveExpense(onDone?: () => void) {
  const invalidate = useInvalidatePocket();
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: ExpenseInput }) => (id ? api.patch(`/api/pocket/expenses/${id}`, body) : api.post("/api/pocket/expenses", body)),
    onSuccess: (_d, v) => {
      toast.success(v.id ? "Expense updated" : "Expense added");
      invalidate();
      onDone?.();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
}

export function useDeleteExpense(onDone?: () => void) {
  const invalidate = useInvalidatePocket();
  return useMutation({
    mutationFn: (id: string) => api.del(`/api/pocket/expenses/${id}`),
    onSuccess: () => {
      toast.success("Expense deleted");
      invalidate();
      onDone?.();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
}
