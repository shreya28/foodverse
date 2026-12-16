"use client";

/** Types and hooks for the /api/v1 intelligence endpoints (agents, ML forecasts, RAG, admin). */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, errorMessage } from "./api";
import { useDemoClock } from "./demo-clock";
import { price } from "./format";

/* ------------------------------------------------------------------ agents */

export interface AgentTraceStep {
  agent: string;
  title: string;
  status: "succeeded" | "failed" | "timed_out" | "skipped";
  attempts: number;
  duration_ms: number;
  tools: string[];
  summary: string;
  error: string;
}

export interface AgentPick {
  id: string;
  /** "swiggy_live" for dishes fetched from Swiggy MCP; absent for the demo catalogue. */
  source?: "swiggy_live";
  name: string;
  restaurant: string;
  restaurant_area?: string;
  distance_km?: number | null;
  rating?: number | null;
  sponsored?: boolean;
  badge?: string | null;
  image_url?: string | null;
  veg?: boolean;
  price: number;
  cuisine: string | null;
  spice_level: number | null;
  score: number;
  why: string[];
  availability: { open: boolean; label: string; mode?: "delivery"; delivery_range?: string | null; ready_in_minutes: number | null; prep_minutes: number | null; walk_minutes: number | null; fits_time: boolean } | null;
  nutrition: { available: boolean; label?: "verified" | "estimate"; calories?: number; protein_g?: number; carbs_g?: number; fat_g?: number } | null;
  deal: { price: number; original_price: number; collect_until: string } | null;
}

export interface ProposedAction {
  action_id: string;
  kind: string;
  summary: string;
  requires_confirmation: boolean;
  expires_at: string;
}

export interface AgentTask {
  id: string;
  status: "running" | "succeeded" | "partial" | "failed";
  planner: "rules" | "llm";
  plan: { steps: { agent: string; reason: string }[]; parsed: { stated_budget: number | null; minutes_available: number | null; group_size: number | null } };
  error: string;
  duration_ms: number | null;
  result: {
    summary?: string;
    summary_source?: "template" | "llm";
    picks?: AgentPick[];
    picks_source?: "swiggy_live" | "demo";
    swiggy_live?: { available: boolean; queries: string[]; considered: number; excluded: Record<string, number>; source_note: string } | null;
    notes?: string[];
    budget?: { cap: number | null; cap_source: string | null; spent_today: number; remaining_month: number | null; safe_daily_spend: number | null; warnings: string[] };
    food_dna?: { hard_rules: string[]; summary: string; personalisation: { model: string | null; history_items?: number; cold_start?: boolean; note?: string } };
    experiences?: { suggestions: { id: string; title: string; price_per_person: number; area: string; link: string }[]; booking: string; summary: string } | null;
    proposed_actions?: ProposedAction[];
    trace: AgentTraceStep[];
    disclaimer?: string;
  };
}

export function useOrchestrate() {
  const { at } = useDemoClock();
  return useMutation({
    mutationFn: (message: string) => api.post<AgentTask>("/api/v1/agents/orchestrate", { message, at }),
    onError: (e) => toast.error(errorMessage(e)),
  });
}

export function useDecideAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, confirm }: { id: string; confirm: boolean }) =>
      api.post<{ status: string; amount?: number }>(`/api/v1/agents/actions/${id}/${confirm ? "confirm" : "decline"}`),
    onSuccess: (r) => {
      if (r.status === "confirmed") {
        toast.success(`Logged ${price(r.amount ?? 0)} in Pocket`);
        qc.invalidateQueries({ predicate: (q) => ["pocket", "dashboard", "budget-forecast"].includes(String(q.queryKey[0])) });
      } else toast("Not logged");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
}

/* ------------------------------------------------------------------ ML: student views */

export interface BudgetForecast {
  month: string;
  spent_so_far: number;
  days_remaining: number;
  projected_month_total: number;
  budget: number | null;
  likely_to_exceed?: boolean;
  probability_over_budget?: number;
  safe_daily_spend?: number;
  unusual_days: { date: string; amount: number; typical: number }[];
  explanation: string[];
  model: { version: string | null; status: string; fitted_on: string };
}

export function useBudgetForecast() {
  return useQuery({ queryKey: ["budget-forecast"], queryFn: () => api.get<BudgetForecast>("/api/v1/ml/budget/forecast") });
}

export interface LearnedTaste {
  model: { version: string; cold_start: boolean | null; history_items?: number; note?: string };
  items: { id: string; name: string; cuisine: string; ml_factors: { content_match: number; similar_students: number; popularity: number } | null }[];
}

export function useLearnedTaste() {
  return useQuery({ queryKey: ["learned-taste"], queryFn: () => api.get<LearnedTaste>("/api/v1/ml/recommendations", { k: 5 }), staleTime: 60_000 });
}

/* ------------------------------------------------------------------ admin */

export interface PipelineRow {
  pipeline: string;
  description: string;
  stage: string;
  every_minutes: number | null;
  max_attempts: number;
  health: "healthy" | "running" | "failing" | "needs_attention" | "never_run";
  last_run: { id: string; status: string; trigger: string; attempt: number; started_at: string; duration_ms: number | null; error: string } | null;
  runs_7d: Record<string, number>;
}

export interface QualityReport {
  checked_at: string | null;
  summary: { pass: number; warn: number; fail: number };
  checks: { dataset: string; check: string; status: "pass" | "warn" | "fail"; metric: number | null; threshold: number | null; remediation: string }[];
}

export interface Approval {
  id: string;
  kind: string;
  title: string;
  payload: Record<string, unknown>;
  requested_by: string;
  created_at: string;
}

export interface ModelRow {
  id: string;
  name: string;
  version: string;
  status: string;
  trained_at: string;
  primary: Record<string, number> | null;
  synthetic: boolean;
}

export const adminKeys = {
  pipelines: ["admin", "pipelines"] as const,
  quality: ["admin", "quality"] as const,
  approvals: ["admin", "approvals"] as const,
  models: ["admin", "models"] as const,
  model: (id: string) => ["admin", "model", id] as const,
  rag: ["admin", "rag"] as const,
};

export const useAdminPipelines = () =>
  useQuery({ queryKey: adminKeys.pipelines, queryFn: () => api.get<{ pipelines: PipelineRow[]; events: Record<string, number> }>("/api/v1/admin/pipeline-status"), refetchInterval: 30_000 });
export const useAdminQuality = () => useQuery({ queryKey: adminKeys.quality, queryFn: () => api.get<QualityReport>("/api/v1/admin/data-quality") });
export const useAdminApprovals = () => useQuery({ queryKey: adminKeys.approvals, queryFn: () => api.get<{ items: Approval[] }>("/api/v1/admin/approvals") });
export const useAdminModels = () => useQuery({ queryKey: adminKeys.models, queryFn: () => api.get<{ items: ModelRow[] }>("/api/v1/ml/models") });
export const useModelMetrics = (id: string | null) =>
  useQuery({ queryKey: adminKeys.model(id ?? ""), queryFn: () => api.get<ModelRow & { metrics: Record<string, unknown>; data_summary: Record<string, unknown> }>(`/api/v1/ml/models/${id}/metrics`), enabled: !!id });
export const useRagAdmin = () =>
  useQuery({
    queryKey: adminKeys.rag,
    queryFn: async () => {
      const [health, metrics] = await Promise.all([
        api.get<{ status: string; retrieval_mode: string; chunks: number; chunks_with_embeddings: number; documents: Record<string, number> }>("/api/v1/rag/health"),
        api.get<{ last_7_days: { queries: number; avg_latency_ms: number; p95_latency_ms: number; grounded_rate: number | null }; latest_evaluation: { at: string; mode: string; cases: number; metrics: Record<string, any> } | null }>("/api/v1/rag/metrics"), // eslint-disable-line @typescript-eslint/no-explicit-any
      ]);
      return { health, metrics };
    },
  });

/** A POST from the admin dashboard that refreshes everything admin-related afterwards. */
export function useAdminAction<T = unknown>(done: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) => api.post<T>(path, body),
    onSuccess: () => {
      toast.success(done);
      qc.invalidateQueries({ queryKey: ["admin"] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
}
