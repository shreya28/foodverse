"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { FoodDna } from "@/lib/types";
import { ErrorState, Skeleton } from "@/components/ui/primitives";
import { DnaDashboard } from "./dna-dashboard";
import { DnaWizard } from "./dna-wizard";
import { DEFAULT_DNA } from "./options";

export function FoodDnaView() {
  const router = useRouter();
  const params = useSearchParams();
  const onboardingParam = params.get("onboarding") === "1";
  const [editing, setEditing] = useState(false);
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["food-dna"],
    queryFn: () => api.get<{ food_dna: FoodDna }>("/api/food-dna").then((r) => r.food_dna),
  });

  if (error) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
  if (isLoading || !data)
    return (
      <div className="mx-auto max-w-2xl space-y-4" aria-busy="true">
        <Skeleton className="h-3 w-full" />
        <Skeleton className="h-96 w-full rounded-[20px]" />
      </div>
    );

  const onboarding = !data.onboarding_completed || onboardingParam;
  if (onboarding) {
    // New users start from sensible defaults; returning users (e.g. ?onboarding=1) keep their answers.
    const initial = data.onboarding_completed ? data : { ...DEFAULT_DNA, ...data, budget_min: data.budget_min || DEFAULT_DNA.budget_min, budget_max: data.budget_max || DEFAULT_DNA.budget_max };
    return <DnaWizard initial={initial} mode="onboarding" onDone={() => router.replace("/")} />;
  }
  if (editing) return <DnaWizard initial={data} mode="edit" onDone={() => setEditing(false)} onCancel={() => setEditing(false)} />;
  return <DnaDashboard dna={data} onEdit={() => setEditing(true)} />;
}
