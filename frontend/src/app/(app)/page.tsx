"use client";

import { motion } from "framer-motion";
import { AlertTriangle, ArrowRight, BadgePercent, Clock3, Sparkles, Store, Target, Wallet } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { FoodDetailModal } from "@/components/food/food-detail";
import { FoodGrid, FoodRail } from "@/components/food/food-grid";
import { MODULES } from "@/components/layout/nav-config";
import { Button, ButtonLink } from "@/components/ui/button";
import { Badge, Card, CountUp, ErrorState, Progress, SectionHeader, Skeleton } from "@/components/ui/primitives";
import { errorMessage } from "@/lib/api";
import { cn, rupees } from "@/lib/format";
import { useDashboard, useMe } from "@/lib/queries";
import type { Dashboard } from "@/lib/types";

const PROMPTS = ["Something spicy under ₹150", "High-protein dinner", "Cheap late-night snack", "Light South Indian breakfast"];

function greeting(slot?: string) {
  return slot === "breakfast" ? "Good morning" : slot === "lunch" ? "Good afternoon" : slot === "evening" ? "Good evening" : "Up late";
}

function Hero({ data }: { data?: Dashboard }) {
  const { data: me } = useMe();
  const router = useRouter();
  const [q, setQ] = useState("");
  const ctx = data?.context;
  return (
    <section className="hero-glow relative overflow-hidden rounded-[28px] border border-sand-200 bg-white px-5 py-8 shadow-soft sm:px-10 sm:py-12">
      <div className="relative max-w-2xl">
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <Badge tone="brand">
            {greeting(ctx?.slot)}
            {me ? `, ${me.first_name}` : ""}
          </Badge>
          {ctx ? (
            <Badge>
              <Clock3 className="size-3" /> {ctx.local_time} · {ctx.slot_label} · {ctx.open_restaurants} of {ctx.total_restaurants} kitchens open
            </Badge>
          ) : (
            <Skeleton className="h-5 w-56 rounded-full" />
          )}
        </div>
        <h1 className="font-display text-4xl font-extrabold leading-[1.05] tracking-tight sm:text-5xl">
          Your food life, <span className="text-brand-500">figured out.</span>
        </h1>
        <p className="mt-3 max-w-xl text-[15px] text-ink-600 sm:text-base">What&apos;s open near SRMIST, what fits your taste and what your budget allows, in one place.</p>

        <form
          className="mt-6 flex items-center gap-2 rounded-full border border-sand-200 bg-white p-1.5 shadow-soft transition-shadow focus-within:border-brand-500 focus-within:ring-4 focus-within:ring-brand-500/15"
          onSubmit={(e) => {
            e.preventDefault();
            router.push(q.trim() ? `/crave-ai?q=${encodeURIComponent(q.trim())}` : "/crave-ai");
          }}
        >
          <Sparkles className="ml-3 size-5 shrink-0 text-brand-500" aria-hidden />
          <label htmlFor="hero-ask" className="sr-only">
            Ask Crave AI what to eat
          </label>
          <input id="hero-ask" value={q} onChange={(e) => setQ(e.target.value)} placeholder="I want something spicy, under ₹150…" className="h-11 min-w-0 flex-1 bg-transparent text-[15px] placeholder:text-ink-400 focus:outline-none" />
          <Button type="submit" className="shrink-0">
            Ask <span className="hidden sm:inline">Crave AI</span>
          </Button>
        </form>
        <div className="mt-3 flex flex-wrap gap-2">
          {PROMPTS.map((p) => (
            <Link key={p} href={`/crave-ai?q=${encodeURIComponent(p)}`} className="rounded-full border border-sand-200 bg-sand-50 px-3 py-1.5 text-xs font-medium text-ink-700 transition-colors hover:border-brand-300 hover:bg-brand-50">
              {p}
            </Link>
          ))}
        </div>
        <div className="mt-7 flex flex-wrap gap-3">
          <ButtonLink href="#explore" variant="dark" size="lg">
            Explore FoodVerse
          </ButtonLink>
          <ButtonLink href="/crave-ai" variant="outline" size="lg">
            <Sparkles className="size-4 text-brand-500" /> Ask Crave AI
          </ButtonLink>
        </div>
      </div>
    </section>
  );
}

function StatCard({ icon: Icon, label, value, sub, href, children, tone = "brand" }: { icon: typeof Wallet; label: string; value: React.ReactNode; sub?: React.ReactNode; href: string; children?: React.ReactNode; tone?: "brand" | "success" }) {
  return (
    <Link href={href} className="group">
      <Card className="h-full p-5 transition-all duration-200 group-hover:-translate-y-0.5 group-hover:shadow-lift">
        <div className="flex items-center justify-between">
          <span className={cn("grid size-9 place-items-center rounded-xl", tone === "brand" ? "bg-brand-50 text-brand-600" : "bg-success-50 text-success-700")}>
            <Icon className="size-[18px]" />
          </span>
          <ArrowRight className="size-4 text-ink-300 transition-transform group-hover:translate-x-0.5 group-hover:text-ink-700" aria-hidden />
        </div>
        <p className="mt-4 text-xs font-medium text-ink-500">{label}</p>
        <p className="mt-0.5 font-display text-2xl font-bold">{value}</p>
        {sub && <p className="mt-1 text-xs text-ink-500">{sub}</p>}
        {children}
      </Card>
    </Link>
  );
}

function Intelligence({ data }: { data?: Dashboard }) {
  if (!data)
    return (
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-40 rounded-[20px]" />
        ))}
      </div>
    );
  const p = data.pocket;
  const todayLeft = p.remaining_today ?? p.safe_daily_spend;
  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
      <StatCard icon={Wallet} label={p.remaining_today != null ? "Left for food today" : "Safe to spend today"} value={p.has_budget ? <CountUp value={Math.max(0, todayLeft ?? 0)} format={(n) => rupees(n)} /> : "Set a budget"} href="/pocket" sub={p.has_budget ? `${rupees(p.remaining_month)} left this month` : "Pocket keeps meals on budget"}>
        {p.has_budget && <Progress value={p.used_pct} tone={p.used_pct >= p.alert_threshold_pct ? "warning" : "brand"} className="mt-3" label="Monthly budget used" />}
      </StatCard>
      <StatCard icon={Store} label="Open near campus" value={<><CountUp value={data.context.open_restaurants} /> <span className="text-base font-semibold text-ink-400">/ {data.context.total_restaurants}</span></>} sub={`${data.context.slot_label} · ${data.context.local_time}`} href="/discover" tone="success" />
      <StatCard icon={Target} label="Average match, top picks" value={<><CountUp value={data.stats.personal_match} />%</>} sub={`${data.stats.saved_count} saved · ${data.stats.meals_discovered} dishes discovered`} href="/food-dna" />
      <StatCard icon={BadgePercent} label="Last Call deals" value={<CountUp value={data.stats.last_call_deals} />} sub="Surplus food at a discount (demo)" href="/last-call" />
    </div>
  );
}

function ModuleGrid() {
  return (
    <section id="explore" className="scroll-mt-32">
      <SectionHeader eyebrow="Explore FoodVerse" title="Seven tools, one food decision engine" description="Each one feeds the same recommendations, so the more you use, the better they get." />
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-7">
        {MODULES.map((m, i) => (
          <motion.div key={m.href} initial={{ opacity: 0, y: 10 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "-40px" }} transition={{ duration: 0.3, delay: i * 0.04 }}>
            <Link href={m.href} className="group flex h-full flex-col rounded-[20px] border border-sand-200 bg-white p-4 transition-all duration-200 hover:-translate-y-0.5 hover:border-brand-200 hover:shadow-lift">
              <span className="grid size-10 place-items-center rounded-xl bg-brand-50 text-brand-600 transition-colors group-hover:bg-brand-500 group-hover:text-white">
                <m.icon className="size-5" />
              </span>
              <span className="mt-3 text-sm font-bold">{m.full}</span>
              <span className="text-xs text-ink-500">{m.blurb}</span>
            </Link>
          </motion.div>
        ))}
      </div>
    </section>
  );
}

export default function HomePage() {
  const { data, isLoading, error, refetch } = useDashboard();
  const [open, setOpen] = useState<string | null>(null);
  const c = data?.collections;
  const late = data?.context.slot === "late_night";

  const rails: { key: keyof Dashboard["collections"]; title: string; desc: string; href: string }[] = [
    ...(late ? [{ key: "late_night" as const, title: "Late-night saviours", desc: "Kitchens that stay open after hours", href: "/discover?slot=late_night" }] : []),
    { key: "under_100", title: "Under ₹100", desc: "Filling food that leaves room in your budget", href: "/discover?max_price=100" },
    { key: "high_protein", title: "High protein", desc: "20 g or more protein (estimated)", href: "/discover?high_protein=1" },
    { key: "last_call", title: "Last Call deals", desc: "Surplus portions, discounted, ready for pickup", href: "/last-call" },
    { key: "popular_near_campus", title: "Popular near campus", desc: "Highest demo ratings that still fit you", href: "/discover?sort=rating" },
    { key: "under_150", title: "Under ₹150", desc: "Proper meals without the guilt", href: "/discover?max_price=150" },
    ...(!late ? [{ key: "late_night" as const, title: "Late-night saviours", desc: "For when the mess has closed", href: "/discover?slot=late_night" }] : []),
  ];

  return (
    <div className="space-y-10">
      <Hero data={data} />
      {error ? <ErrorState message={errorMessage(error)} onRetry={() => refetch()} /> : <Intelligence data={data} />}

      {data?.pocket.alerts.slice(0, 1).map((a) => (
        <div key={a.title} role="status" className={cn("flex items-start gap-3 rounded-2xl px-4 py-3 text-sm", a.level === "danger" ? "bg-danger-50 text-danger-600" : a.level === "warning" ? "bg-warning-50 text-warning-600" : "bg-info-50 text-info-600")}>
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <p>
            <span className="font-semibold">{a.title}.</span> {a.message}{" "}
            <Link href="/pocket" className="font-semibold underline">
              Open Pocket
            </Link>
          </p>
        </div>
      ))}

      <section>
        <SectionHeader
          eyebrow={data ? `Right now · ${data.context.local_time}` : "Right now"}
          title="Top picks for you"
          description="Ranked on your Food DNA, budget, what's open and nutrition."
          action={
            <ButtonLink href="/discover" variant="ghost" size="sm">
              See all <ArrowRight className="size-3.5" />
            </ButtonLink>
          }
        />
        <FoodGrid items={data?.top_picks.slice(0, 8)} loading={isLoading} onOpen={setOpen} />
      </section>

      <ModuleGrid />

      {rails.map((r) =>
        c && c[r.key].length === 0 ? null : (
          <section key={r.key}>
            <SectionHeader
              title={r.title}
              description={r.desc}
              action={
                <ButtonLink href={r.href} variant="ghost" size="sm">
                  View <ArrowRight className="size-3.5" />
                </ButtonLink>
              }
            />
            <FoodRail items={c?.[r.key]} loading={isLoading} onOpen={setOpen} label={r.title} />
          </section>
        ),
      )}

      <FoodDetailModal id={open} onClose={() => setOpen(null)} />
    </div>
  );
}
