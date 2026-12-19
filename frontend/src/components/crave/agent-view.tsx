"use client";

import { motion } from "framer-motion";
import { ArrowLeft, ArrowUp, Bot, CheckCircle2, Clock3, Dna, Leaf, ShieldCheck, Star, TimerOff, Wallet, XCircle } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { PoweredBySwiggy } from "@/components/live/powered-by-swiggy";
import { Button } from "@/components/ui/button";
import { Badge, Card, EmptyState, Skeleton, Textarea } from "@/components/ui/primitives";
import { cn, label, CUISINE_LABELS, price, rupees } from "@/lib/format";
import { type AgentPick, type AgentTask, type AgentTraceStep, useDecideAction, useOrchestrate } from "@/lib/intelligence";

const EXAMPLES = [
  "I have ₹150 left for today. I want something spicy, preferably South Indian, and I have a class in 30 minutes.",
  "Cheap dinner deal tonight, I'm broke",
  "Plan a dinner with 3 friends this weekend, around ₹400 each",
];

const STATUS: Record<AgentTraceStep["status"], { tone: "success" | "danger" | "warning" | "neutral"; icon: React.ReactNode; text: string }> = {
  succeeded: { tone: "success", icon: <CheckCircle2 className="size-3.5" />, text: "Done" },
  failed: { tone: "danger", icon: <XCircle className="size-3.5" />, text: "Failed" },
  timed_out: { tone: "warning", icon: <TimerOff className="size-3.5" />, text: "Timed out" },
  skipped: { tone: "neutral", icon: null, text: "Skipped" },
};

function PickCard({ p, rank }: { p: AgentPick; rank: number }) {
  const live = p.source === "swiggy_live";
  return (
    <Card className="p-4">
      {/* Each live card is standalone, so it carries its own attribution, on its own row (Swiggy brand guidelines). */}
      {live && <PoweredBySwiggy compact className="-ml-2 -mt-2 mb-1" />}
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-2xs font-semibold uppercase tracking-[0.12em] text-brand-600">{rank === 0 ? "Best fit" : `Option ${rank + 1}`}</p>
          <h3 className="truncate font-display text-base font-bold">{p.name}</h3>
          <p className="text-sm text-ink-500">
            {p.restaurant}
            {live ? (p.restaurant_area ? ` · ${p.restaurant_area}` : "") : p.cuisine ? ` · ${label(CUISINE_LABELS, p.cuisine)}` : ""}
            {live && p.distance_km != null && ` · ${p.distance_km} km`}
          </p>
        </div>
        <div className="text-right">
          <p className="font-display text-lg font-bold tabular">{price(p.deal?.price ?? p.price)}</p>
          {p.deal && <p className="text-2xs text-ink-500 line-through">{rupees(p.deal.original_price)}</p>}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5">
        {p.availability?.ready_in_minutes != null && (
          <Badge tone={p.availability.fits_time ? "success" : "warning"}>
            <Clock3 className="size-3" /> {p.availability.mode === "delivery" ? "Delivers in" : "Ready in"} ~{p.availability.ready_in_minutes} min
          </Badge>
        )}
        {live && p.rating != null && (
          <Badge tone="neutral">
            <Star className="size-3" /> {p.rating} on Swiggy
          </Badge>
        )}
        {live && p.badge && <Badge tone="brand">{p.badge}</Badge>}
        {live && p.sponsored && <Badge tone="warning">Sponsored on Swiggy</Badge>}
        {live && <Badge tone="neutral">Nutrition not provided by Swiggy</Badge>}
        {p.nutrition?.available && (
          <Badge tone={p.nutrition.label === "verified" ? "success" : "neutral"} title="Nutrition values are estimates unless marked verified">
            <Leaf className="size-3" /> {p.nutrition.calories} kcal · {p.nutrition.protein_g} g protein · {p.nutrition.label === "verified" ? "Verified" : "Estimate"}
          </Badge>
        )}
        {p.deal && <Badge tone="brand">Last Call deal</Badge>}
      </div>
      <ul className="mt-3 space-y-1 text-sm text-ink-700">
        {p.why.map((w) => (
          <li key={w} className="flex gap-2">
            <span className="mt-2 size-1 shrink-0 rounded-full bg-brand-500" aria-hidden />
            {w}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Trace({ steps }: { steps: AgentTraceStep[] }) {
  return (
    <ol className="space-y-2" aria-label="What each agent did">
      {steps.map((s, i) => {
        const st = STATUS[s.status];
        return (
          <motion.li key={s.agent} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.06 }}
            className="flex items-start gap-3 rounded-2xl bg-sand-50 px-3 py-2.5">
            <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full bg-white text-xs font-bold shadow-soft">{i + 1}</span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <p className="text-sm font-semibold">{s.title}</p>
                <Badge tone={st.tone}>
                  {st.icon} {st.text}
                </Badge>
                <span className="text-2xs text-ink-500 tabular">
                  {s.duration_ms} ms{s.attempts > 1 ? ` · ${s.attempts} attempts` : ""}
                </span>
              </div>
              <p className="mt-0.5 text-sm text-ink-600">{s.summary || s.error}</p>
              {s.tools.length > 0 && <p className="mt-0.5 text-2xs text-ink-400">Used: {[...new Set(s.tools)].join(", ")}</p>}
            </div>
          </motion.li>
        );
      })}
    </ol>
  );
}

function Result({ task }: { task: AgentTask }) {
  const r = task.result;
  const decide = useDecideAction();
  const [decided, setDecided] = useState<Record<string, string>>({});
  if (task.status === "failed") {
    return (
      <div className="space-y-4">
        <Card className="border-danger-50 p-4 text-sm text-danger-600">{task.error}</Card>
        <Trace steps={r.trace} />
      </div>
    );
  }
  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_340px]">
      <div className="space-y-4">
        <Card className="p-4">
          <div className="flex items-center gap-2">
            <Bot className="size-4 text-brand-600" />
            <p className="text-sm font-semibold">Orchestrator</p>
            <Badge tone="neutral">{r.summary_source === "llm" ? "Worded by AI from agent facts" : "Written from agent facts"}</Badge>
            {task.status === "partial" && <Badge tone="warning">Some agents didn&apos;t finish</Badge>}
          </div>
          <p className="mt-2 text-[15px] leading-relaxed">{r.summary}</p>
          {r.notes?.map((n) => (
            <p key={n} className="mt-2 rounded-xl bg-warning-50 px-3 py-2 text-sm text-warning-600">
              {n}
            </p>
          ))}
        </Card>

        {r.proposed_actions?.map((a) => (
          <Card key={a.action_id} className="flex flex-wrap items-center justify-between gap-3 border-brand-100 p-4">
            <div>
              <p className="text-sm font-semibold">{a.summary}?</p>
              <p className="text-2xs text-ink-500">Nothing changes in Pocket unless you confirm.</p>
            </div>
            {decided[a.action_id] ? (
              <Badge tone={decided[a.action_id] === "confirmed" ? "success" : "neutral"}>{decided[a.action_id] === "confirmed" ? "Logged" : "Not logged"}</Badge>
            ) : (
              <div className="flex gap-2">
                <Button size="sm" variant="ghost" disabled={decide.isPending}
                  onClick={() => decide.mutate({ id: a.action_id, confirm: false }, { onSuccess: () => setDecided((d) => ({ ...d, [a.action_id]: "declined" })) })}>
                  Not now
                </Button>
                <Button size="sm" loading={decide.isPending}
                  onClick={() => decide.mutate({ id: a.action_id, confirm: true }, { onSuccess: () => setDecided((d) => ({ ...d, [a.action_id]: "confirmed" })) })}>
                  Confirm
                </Button>
              </div>
            )}
          </Card>
        ))}

        {r.picks && r.picks.length > 0 ? (
          <div className="grid gap-3 md:grid-cols-2">
            {r.picks.map((p, i) => (
              <PickCard key={p.id} p={p} rank={i} />
            ))}
          </div>
        ) : (
          <EmptyState icon={<Bot className="size-6" />} title="No dish fits every rule" description="Try a higher budget, more time or fewer restrictions." />
        )}

        {r.experiences && r.experiences.suggestions.length > 0 && (
          <Card className="p-4">
            <p className="text-sm font-semibold">Group experiences</p>
            <ul className="mt-2 space-y-1.5 text-sm">
              {r.experiences.suggestions.map((e) => (
                <li key={e.id}>
                  <Link className="font-semibold text-brand-700 hover:underline" href={e.link}>
                    {e.title}
                  </Link>{" "}
                  · {rupees(e.price_per_person)} each · {e.area}
                </li>
              ))}
            </ul>
            <p className="mt-2 text-2xs text-ink-500">{r.experiences.booking}</p>
          </Card>
        )}
        {r.disclaimer && <p className="text-2xs text-ink-500">{r.disclaimer}</p>}
      </div>

      <aside className="space-y-4">
        <Card className="p-4">
          <p className="flex items-center gap-2 text-sm font-semibold">
            <Wallet className="size-4 text-brand-600" /> Budget
          </p>
          <p className="mt-1 text-sm text-ink-700">
            {r.budget?.cap != null ? (
              <>
                Cap <span className="font-semibold">{rupees(r.budget.cap)}</span> · {r.budget.cap_source}
              </>
            ) : (
              "No cap: price only affects ranking."
            )}
          </p>
          {r.budget?.warnings?.map((w) => (
            <p key={w} className="mt-1 text-2xs text-warning-600">
              {w}
            </p>
          ))}
        </Card>
        <Card className="p-4">
          <p className="flex items-center gap-2 text-sm font-semibold">
            <Dna className="size-4 text-brand-600" /> Food DNA rules
          </p>
          <p className="mt-1 text-sm text-ink-700">{r.food_dna?.hard_rules.length ? r.food_dna.hard_rules.join(" · ") : "No hard rules set."}</p>
          <p className="mt-1 text-2xs text-ink-500">
            {r.food_dna?.personalisation.model ? `Personalised by ${r.food_dna.personalisation.model}` : "Rule-based ranking (no approved model yet)"}
          </p>
        </Card>
        <Card className="p-4">
          <p className="mb-3 flex items-center gap-2 text-sm font-semibold">
            <ShieldCheck className="size-4 text-brand-600" /> Agent trace
            <span className="ml-auto text-2xs font-normal text-ink-500">
              {task.planner === "llm" ? "AI-assisted plan" : "Rule-based plan"} · {task.duration_ms} ms
            </span>
          </p>
          <Trace steps={r.trace} />
        </Card>
      </aside>
    </div>
  );
}

export function AgentView() {
  const [text, setText] = useState("");
  const run = useOrchestrate();
  const submit = (msg: string) => {
    const m = msg.trim();
    if (m.length >= 3) run.mutate(m);
  };
  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <Link href="/crave-ai" className="mb-2 inline-flex items-center gap-1 text-sm text-ink-500 hover:text-ink-800">
            <ArrowLeft className="size-4" /> Crave AI chat
          </Link>
          <h1 className="font-display text-2xl font-bold">Crave AI agents</h1>
          <p className="max-w-2xl text-sm text-ink-500">
            Specialist agents check your Food DNA, budget, live Swiggy dishes near campus (when connected), what&apos;s open, timing, nutrition, Last Call deals and group plans. They only read
            your own data and never spend, book or log anything without your confirmation.
          </p>
        </div>
      </div>

      <Card className="p-4">
        <form onSubmit={(e) => { e.preventDefault(); submit(text); }} className="flex items-end gap-2">
          <label htmlFor="agent-msg" className="sr-only">What do you need?</label>
          <Textarea id="agent-msg" rows={2} maxLength={500} value={text} onChange={(e) => setText(e.target.value)}
            placeholder="e.g. I have ₹150 left and a class in 30 minutes, something spicy"
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(text); } }} className="flex-1" />
          <Button type="submit" size="icon" aria-label="Run agents" loading={run.isPending} disabled={text.trim().length < 3}>
            <ArrowUp className="size-4" />
          </Button>
        </form>
        <div className="mt-3 flex flex-wrap gap-2">
          {EXAMPLES.map((e) => (
            <button key={e} type="button" onClick={() => { setText(e); submit(e); }}
              className={cn("rounded-full border border-sand-200 px-3 py-1.5 text-left text-xs text-ink-700 hover:border-brand-200 hover:bg-brand-50")}>
              {e}
            </button>
          ))}
        </div>
      </Card>

      {run.isPending && (
        <div className="space-y-3" role="status" aria-label="Agents are working">
          <Skeleton className="h-24" />
          <div className="grid gap-3 md:grid-cols-2">
            <Skeleton className="h-40" />
            <Skeleton className="h-40" />
          </div>
        </div>
      )}
      {run.data && !run.isPending && <Result key={run.data.id} task={run.data} />}
    </div>
  );
}
