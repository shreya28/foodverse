"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { FoodItem } from "@/lib/types";

export type Reference = { calories: number; protein_g: number; carbs_g: number; fat_g: number; fibre_g: number };

export interface CompareItem extends FoodItem {
  fit_score: number;
  protein_per_100kcal: number;
  rupees_per_10g_protein: number;
  constraint_warning: string | null;
}

export type WinnerKey = "lowest_calories" | "highest_protein" | "lowest_fat" | "highest_fibre" | "best_value_protein" | "best_for_you";

export interface CompareResult {
  items: CompareItem[];
  winners: Record<WinnerKey, string[]>;
  priority: "light" | "balanced" | "high_protein" | "indulgent";
  reference: Reference;
  disclaimer: string;
}

export function useNutritionSearch(q: string) {
  return useQuery({
    queryKey: ["nutrition", "items", q],
    queryFn: () => api.get<{ items: FoodItem[]; reference: Reference }>("/api/nutrition/items", { q: q || null }),
    placeholderData: (prev) => prev,
    staleTime: 60_000,
  });
}

export function useCompare(ids: string[]) {
  return useQuery({
    queryKey: ["nutrition", "compare", ids],
    queryFn: () => api.get<CompareResult>("/api/nutrition/compare", { ids: ids.join(",") }),
    enabled: ids.length >= 2,
    placeholderData: (prev) => prev,
  });
}

export const WINNER_LABELS: Record<WinnerKey, string> = {
  best_for_you: "Best fit for you",
  highest_protein: "Most protein",
  lowest_calories: "Fewest calories",
  lowest_fat: "Least fat",
  highest_fibre: "Most fibre",
  best_value_protein: "Best protein per ₹",
};

export const PRIORITY_LABELS: Record<CompareResult["priority"], string> = {
  light: "light meals",
  balanced: "balanced meals",
  high_protein: "high protein",
  indulgent: "indulgent treats",
};

/** Distinct series colours for up to four dishes. */
export const DISH_COLORS = ["#fc8019", "#202124", "#16845b", "#2f5fd0"];
