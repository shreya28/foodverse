"use client";

import { Activity, Database, FlaskConical, Gauge, Lock, Play, RotateCcw } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Badge, Card, EmptyState, ErrorState, Segmented, Skeleton } from "@/components/ui/primitives";
import { ApiError, errorMessage } from "@/lib/api";
import { dateLabel, timeLabel } from "@/lib/format";
import {
  type Approval,
  type PipelineRow,
  useAdminAction,
  useAdminApprovals,
  useAdminModels,
  useAdminPipelines,
  useAdminQuality,
  useModelMetrics,
  useRagAdmin,
} from "@/lib/intelligence";
import { useMe } from "@/lib/queries";

type Tab = "pipelines" | "quality" | "models" | "rag";

const HEALTH: Record<PipelineRow["health"], "success" | "brand" | "danger" | "warning" | "neutral"> = {
  healthy: "success",
  running: "brand",
  failing: "warning",
  needs_attention: "danger",
  never_run: "neutral",
};

const fmt = (v: unknown) => (typeof v === "number" ? (Number.isInteger(v) ? String(v) : v.toFixed(3)) : v == null ? "—" : String(v));
const when = (iso: string) => `${dateLabel(iso)} ${timeLabel(iso)}`;

function Pipelines() {
  const { data, error, isLoading, refetch } = useAdminPipelines();
  const act = useAdminAction("Pipeline run finished");
  if (isLoading) return <Skeleton className="h-96" />;
  if (error || !data) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
  return (
    <div className="space-y-3">
      <p className="text-sm text-ink-500">
        Events: {Object.entries(data.events).map(([k, v]) => `${v} ${k}`).join(" · ") || "none yet"}. Scheduled runs come from the cron trigger; you can also run or retry here.
      </p>
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-2xs uppercase tracking-wider text-ink-500">
            <tr>
              <th className="px-4 py-3">Pipeline</th>
              <th className="px-4 py-3">Health</th>
              <th className="px-4 py-3">Last run</th>
              <th className="px-4 py-3">7 days</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody>
            {data.pipelines.map((p) => (
              <tr key={p.pipeline} className="border-t border-sand-100 align-top">
                <td className="px-4 py-3">
                  <p className="font-semibold">{p.pipeline}</p>
                  <p className="text-2xs text-ink-500">{p.description}</p>
                </td>
                <td className="px-4 py-3">
                  <Badge tone={HEALTH[p.health]}>{p.health.replace("_", " ")}</Badge>
                </td>
                <td className="px-4 py-3 text-2xs text-ink-600">
                  {p.last_run ? (
                    <>
                      {p.last_run.status} · {when(p.last_run.started_at)}
                      {p.last_run.duration_ms != null && ` · ${p.last_run.duration_ms} ms`}
                      {p.last_run.error && <p className="mt-1 max-w-xs text-danger-600">{p.last_run.error}</p>}
                    </>
                  ) : (
                    "Never"
                  )}
                </td>
                <td className="px-4 py-3 text-2xs text-ink-600">{Object.entries(p.runs_7d).map(([k, v]) => `${v} ${k}`).join(", ") || "—"}</td>
                <td className="px-4 py-3">
                  <div className="flex justify-end gap-1">
                    {p.last_run?.status === "failed" && (
                      <Button size="icon-sm" variant="outline" aria-label={`Retry ${p.pipeline}`} disabled={act.isPending}
                        onClick={() => act.mutate({ path: `/api/v1/admin/pipelines/${p.pipeline}/retry` })}>
                        <RotateCcw className="size-3.5" />
                      </Button>
                    )}
                    <Button size="icon-sm" variant="outline" aria-label={`Run ${p.pipeline} now`} disabled={act.isPending}
                      onClick={() => act.mutate({ path: `/api/v1/admin/pipelines/${p.pipeline}/run` })}>
                      <Play className="size-3.5" />
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

function Quality() {
  const { data, error, isLoading, refetch } = useAdminQuality();
  if (isLoading) return <Skeleton className="h-80" />;
  if (error || !data) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
  if (!data.checked_at) return <EmptyState icon={<Gauge className="size-6" />} title="No quality run yet" description="Run the quality.check pipeline from the Pipelines tab." />;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-ink-500">Checked {when(data.checked_at)}:</span>
        <Badge tone="success">{data.summary.pass} pass</Badge>
        <Badge tone="warning">{data.summary.warn} warn</Badge>
        <Badge tone="danger">{data.summary.fail} fail</Badge>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        {data.checks.map((c) => (
          <Card key={`${c.dataset}-${c.check}`} className="p-4">
            <div className="flex items-center justify-between gap-2">
              <p className="text-sm font-semibold">{c.check.replace(/_/g, " ")}</p>
              <Badge tone={c.status === "pass" ? "success" : c.status === "warn" ? "warning" : "danger"}>{c.status}</Badge>
            </div>
            <p className="text-2xs text-ink-500">
              {c.dataset} · value {fmt(c.metric)} · threshold {fmt(c.threshold)}
            </p>
            {c.status !== "pass" && c.remediation && <p className="mt-2 text-sm text-ink-700">{c.remediation}</p>}
          </Card>
        ))}
      </div>
    </div>
  );
}

function ApprovalCard({ a }: { a: Approval }) {
  const act = useAdminAction("Decision recorded");
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <Badge tone="brand">{a.kind.replace(/_/g, " ")}</Badge>
          <p className="mt-1 text-sm font-semibold">{a.title}</p>
          <p className="text-2xs text-ink-500">
            Requested by {a.requested_by} · {when(a.created_at)}
            {a.payload.synthetic_evaluation === true && " · evaluated on synthetic data"}
          </p>
        </div>
        <div className="flex gap-2">
          <Button size="sm" variant="ghost" disabled={act.isPending}
            onClick={() => act.mutate({ path: `/api/v1/admin/approvals/${a.id}/decision`, body: { approve: false } })}>
            Reject
          </Button>
          <Button size="sm" loading={act.isPending}
            onClick={() => {
              if (window.confirm(`Approve "${a.title}"? This takes effect immediately.`)) act.mutate({ path: `/api/v1/admin/approvals/${a.id}/decision`, body: { approve: true } });
            }}>
            Approve
          </Button>
        </div>
      </div>
    </Card>
  );
}

function MetricsTable({ title, rows, first = "Approach" }: { title: string; rows: Record<string, Record<string, unknown>>; first?: string }) {
  const cols = [...new Set(Object.values(rows).flatMap((r) => Object.keys(r)))].filter((c) => c !== "users_evaluated");
  return (
    <div className="overflow-x-auto">
      <p className="mb-1 text-2xs font-semibold uppercase tracking-wider text-ink-500">{title}</p>
      <table className="w-full text-sm tabular">
        <thead className="text-left text-2xs text-ink-500">
          <tr>
            <th className="py-1 pr-3">{first}</th>
            {cols.map((c) => (
              <th key={c} className="py-1 pr-3">{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Object.entries(rows).map(([name, r]) => (
            <tr key={name} className="border-t border-sand-100">
              <td className="py-1 pr-3 font-semibold">{name.replace(/_/g, " ")}</td>
              {cols.map((c) => (
                <td key={c} className="py-1 pr-3">{fmt(r[c])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Models() {
  const models = useAdminModels();
  const approvals = useAdminApprovals();
  const train = useAdminAction("Training finished");
  const [open, setOpen] = useState<string | null>(null);
  const detail = useModelMetrics(open);
  if (models.isLoading || approvals.isLoading) return <Skeleton className="h-96" />;
  if (models.error) return <ErrorState message={errorMessage(models.error)} onRetry={() => models.refetch()} />;
  const m = detail.data?.metrics as { model?: Record<string, unknown>; baselines?: Record<string, Record<string, unknown>>; cold_start?: Record<string, Record<string, unknown>> } | undefined;
  return (
    <div className="space-y-5">
      <section className="space-y-2">
        <h2 className="text-sm font-bold">Pending approvals</h2>
        {approvals.data?.items.length ? approvals.data.items.map((a) => <ApprovalCard key={a.id} a={a} />) : <p className="text-sm text-ink-500">Nothing waiting for a decision.</p>}
      </section>
      <section className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold">Model registry</h2>
          <div className="flex gap-2">
            {(["recommender", "demand", "budget"] as const).map((n) => (
              <Button key={n} size="sm" variant="outline" disabled={train.isPending} onClick={() => train.mutate({ path: `/api/v1/ml/models/${n}/train` })}>
                <FlaskConical className="size-3.5" /> Train {n}
              </Button>
            ))}
          </div>
        </div>
        <p className="text-2xs text-ink-500">Training creates a candidate only. A candidate that beats production files an approval request; nothing goes live without one.</p>
        <Card className="divide-y divide-sand-100">
          {models.data?.items.map((r) => (
            <div key={r.id}>
              <button type="button" onClick={() => setOpen(open === r.id ? null : r.id)} className="flex w-full flex-wrap items-center gap-2 px-4 py-3 text-left hover:bg-sand-50">
                <span className="font-semibold">{r.name}</span>
                <span className="text-2xs text-ink-500">{r.version}</span>
                <Badge tone={r.status === "production" ? "success" : r.status === "candidate" ? "brand" : "neutral"}>{r.status}</Badge>
                {r.synthetic && <Badge tone="warning">synthetic evaluation</Badge>}
                <span className="ml-auto text-2xs text-ink-500">
                  {r.primary && Object.entries(r.primary).filter(([k]) => ["ndcg@10", "mae", "rmse"].includes(k)).map(([k, v]) => `${k} ${fmt(v)}`).join(" · ")}
                </span>
              </button>
              {open === r.id && (
                <div className="space-y-4 bg-sand-50/60 px-4 py-4">
                  {detail.isLoading && <Skeleton className="h-32" />}
                  {m?.model && <MetricsTable title="Held-out test set" rows={{ model: m.model, ...(m.baselines ?? {}) }} />}
                  {m?.cold_start && <MetricsTable title="New students (no history)" rows={m.cold_start} />}
                  {detail.data?.data_summary && (
                    <p className="text-2xs text-ink-500">{String((detail.data.data_summary as { note?: string }).note ?? "")}</p>
                  )}
                </div>
              )}
            </div>
          ))}
          {!models.data?.items.length && <p className="px-4 py-6 text-sm text-ink-500">No models trained yet.</p>}
        </Card>
      </section>
    </div>
  );
}

function Rag() {
  const { data, error, isLoading, refetch } = useRagAdmin();
  const evaluate = useAdminAction("Evaluation stored");
  const reindex = useAdminAction("Knowledge base re-indexed");
  if (isLoading) return <Skeleton className="h-80" />;
  if (error || !data) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
  const { health, metrics } = data;
  const ev = metrics.latest_evaluation;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-4">
        {[
          ["Chunks", health.chunks],
          ["With embeddings", health.chunks_with_embeddings],
          ["Queries (7 days)", metrics.last_7_days.queries],
          ["p95 latency", `${metrics.last_7_days.p95_latency_ms} ms`],
        ].map(([k, v]) => (
          <Card key={String(k)} className="p-4">
            <p className="text-2xs text-ink-500">{k}</p>
            <p className="font-display text-xl font-bold tabular">{v}</p>
          </Card>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={health.retrieval_mode === "hybrid" ? "success" : "warning"}>{health.retrieval_mode === "hybrid" ? "Hybrid retrieval" : "Full-text only (no embedding key)"}</Badge>
        <Button size="sm" variant="outline" disabled={reindex.isPending} onClick={() => reindex.mutate({ path: "/api/v1/rag/reindex" })}>
          <Database className="size-3.5" /> Re-index
        </Button>
        <Button size="sm" variant="outline" disabled={evaluate.isPending} onClick={() => evaluate.mutate({ path: "/api/v1/rag/evaluate" })}>
          <FlaskConical className="size-3.5" /> Run evaluation
        </Button>
      </div>
      {ev ? (
        <Card className="space-y-3 p-4">
          <p className="text-sm font-semibold">
            Latest evaluation · {when(ev.at)} · {ev.cases} questions · {ev.mode}
          </p>
          <MetricsTable title="Retrieval" first="Question type" rows={ev.metrics.retrieval} />
          <p className="text-sm text-ink-700">
            Off-topic questions declined: {ev.metrics.abstention.correctly_abstained}/{ev.metrics.abstention.out_of_scope_cases} · Citation validity{" "}
            {fmt(ev.metrics.answers.citation_validity)} · Number faithfulness {fmt(ev.metrics.answers.number_faithfulness)}
          </p>
          <p className="text-2xs text-ink-500">{ev.metrics.note}</p>
        </Card>
      ) : (
        <p className="text-sm text-ink-500">No evaluation run yet.</p>
      )}
    </div>
  );
}

export function IntelligenceDashboard() {
  const me = useMe();
  const [tab, setTab] = useState<Tab>("pipelines");
  const probe = useAdminPipelines();
  if (me.isLoading) return <Skeleton className="m-6 h-96" />;
  const forbidden = me.data?.role !== "admin" || me.data.is_demo || (probe.error instanceof ApiError && probe.error.status === 404);
  if (forbidden) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <EmptyState icon={<Lock className="size-6" />} title="Administrators only" description="This dashboard is available to FoodVerse administrator accounts." />
      </div>
    );
  }
  return (
    <div className="mx-auto max-w-6xl space-y-5 px-4 py-6 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-2xs font-semibold uppercase tracking-[0.14em] text-brand-600">Admin</p>
          <h1 className="flex items-center gap-2 font-display text-2xl font-bold">
            <Activity className="size-5" /> Intelligence dashboard
          </h1>
          <p className="text-sm text-ink-500">Pipelines, data quality, models and the knowledge base. Every action here is audited.</p>
        </div>
        <Segmented<Tab>
          ariaLabel="Dashboard section"
          value={tab}
          onChange={setTab}
          options={[
            { value: "pipelines", label: "Pipelines" },
            { value: "quality", label: "Data quality" },
            { value: "models", label: "Models" },
            { value: "rag", label: "Knowledge base" },
          ]}
        />
      </div>
      {tab === "pipelines" && <Pipelines />}
      {tab === "quality" && <Quality />}
      {tab === "models" && <Models />}
      {tab === "rag" && <Rag />}
    </div>
  );
}
