"use client";

import { motion } from "framer-motion";
import { Activity, LogOut, MapPin, MoreHorizontal, Search, UtensilsCrossed } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { DropdownMenu as DM } from "radix-ui";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, navigateAfterAuthChange } from "@/lib/api";
import { cn } from "@/lib/format";
import { useMe, useMeta } from "@/lib/queries";
import { useMounted } from "@/lib/use-mounted";
import { Modal } from "@/components/ui/dialog";
import { Munchi } from "@/components/munchi/munchi";
import { DemoClockControl } from "./demo-clock-control";
import { ACCOUNT_LINKS, isActive, MOBILE_TABS, MODULES } from "./nav-config";

export function Logo({ className }: { className?: string }) {
  return (
    <Link href="/" className={cn("group inline-flex items-center gap-2", className)} aria-label="FoodVerse home" data-tour="logo">
      <span className="grid size-9 place-items-center rounded-xl bg-brand-500 text-white shadow-brand transition-transform duration-200 group-hover:-rotate-6">
        <UtensilsCrossed className="size-[18px]" strokeWidth={2.4} />
      </span>
      <span className="leading-none">
        <span className="block text-2xs font-semibold uppercase tracking-[0.16em] text-ink-500">Swiggy</span>
        <span className="block font-display text-lg font-extrabold tracking-tight">FoodVerse</span>
      </span>
      <span className="ml-1 hidden rounded-full border border-sand-300 px-2 py-0.5 text-2xs font-semibold text-ink-500 sm:inline">Concept</span>
    </Link>
  );
}

function UserMenu() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const initials = (me?.full_name ?? "")
    .split(" ")
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

  async function logout() {
    try {
      await api.post("/api/auth/logout");
    } finally {
      qc.clear();
      navigateAfterAuthChange("/login");
    }
  }

  return (
    <DM.Root>
      <DM.Trigger className="grid size-9 place-items-center rounded-full bg-ink-900 text-xs font-bold text-white transition-transform hover:scale-105" aria-label="Account menu" data-tour="account">
        {initials || "·"}
      </DM.Trigger>
      <DM.Portal>
        <DM.Content align="end" sideOffset={8} className="z-50 w-60 rounded-2xl border border-sand-200 bg-white p-2 shadow-lift">
          {me && (
            <div className="px-2.5 pb-2 pt-1.5">
              <p className="truncate text-sm font-bold">{me.full_name}</p>
              <p className="truncate text-xs text-ink-500">{me.email}</p>
              {me.is_demo && <p className="mt-1 text-2xs font-semibold text-brand-600">Demo account</p>}
            </div>
          )}
          <DM.Separator className="my-1 h-px bg-sand-100" />
          {ACCOUNT_LINKS.map((l) => (
            <DM.Item key={l.href} asChild>
              <Link href={l.href} className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-sm outline-none data-[highlighted]:bg-sand-50">
                <l.icon className="size-4 text-ink-500" /> {l.label}
              </Link>
            </DM.Item>
          ))}
          {me?.role === "admin" && !me.is_demo && (
            <DM.Item asChild>
              <Link href="/admin/intelligence" className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-sm outline-none data-[highlighted]:bg-sand-50">
                <Activity className="size-4 text-ink-500" /> Intelligence dashboard
              </Link>
            </DM.Item>
          )}
          <DM.Item onSelect={logout} className="flex cursor-pointer items-center gap-2.5 rounded-xl px-2.5 py-2 text-sm text-danger-600 outline-none data-[highlighted]:bg-danger-50">
            <LogOut className="size-4" /> Log out
          </DM.Item>
        </DM.Content>
      </DM.Portal>
    </DM.Root>
  );
}

function HeaderSearch() {
  const router = useRouter();
  const [q, setQ] = useState("");
  return (
    <form
      role="search"
      data-tour="search"
      className="relative hidden w-full max-w-xs lg:block"
      onSubmit={(e) => {
        e.preventDefault();
        router.push(q.trim() ? `/discover?q=${encodeURIComponent(q.trim())}` : "/discover");
      }}
    >
      <label htmlFor="global-search" className="sr-only">
        Search dishes and restaurants
      </label>
      <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-ink-400" aria-hidden />
      <input
        id="global-search"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Search dosa, biryani, shawarma…"
        className="h-10 w-full rounded-full border border-sand-200 bg-sand-50 pl-10 pr-4 text-sm transition-colors placeholder:text-ink-400 focus:border-brand-500 focus:bg-white focus:outline-none focus:ring-4 focus:ring-brand-500/15"
      />
    </form>
  );
}

function ModuleNav() {
  const pathname = usePathname();
  return (
    <nav aria-label="FoodVerse modules" className="border-t border-sand-100">
      <div className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-4 scrollbar-none sm:px-6 lg:px-8">
        {MODULES.map((m) => {
          const active = isActive(pathname, m.href);
          return (
            <Link
              key={m.href}
              href={m.href}
              aria-current={active ? "page" : undefined}
              data-tour={`nav-${m.href.slice(1)}`}
              className={cn("relative flex h-11 shrink-0 items-center gap-1.5 px-3 text-[13px] font-semibold transition-colors", active ? "text-ink-900" : "text-ink-500 hover:text-ink-900")}
            >
              <m.icon className={cn("size-4", active ? "text-brand-500" : "")} aria-hidden />
              {m.label}
              {active && <motion.span layoutId="module-underline" className="absolute inset-x-2 bottom-0 h-0.5 rounded-full bg-brand-500" transition={{ duration: 0.25, ease: "easeOut" }} />}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}

function MobileNav() {
  const pathname = usePathname();
  const [more, setMore] = useState(false);
  const extra = [...MODULES.filter((m) => !MOBILE_TABS.some((t) => t.href === m.href)), ...ACCOUNT_LINKS.map((a) => ({ ...a, full: a.label, blurb: "" }))];
  return (
    <>
      <nav aria-label="Primary" className="fixed inset-x-0 bottom-0 z-40 border-t border-sand-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden">
        <div className="grid grid-cols-5">
          {MOBILE_TABS.map((t) => {
            const active = isActive(pathname, t.href);
            return (
              <Link key={t.href} href={t.href} aria-current={active ? "page" : undefined} data-tour={`nav-${t.href.slice(1)}`} className={cn("flex flex-col items-center gap-0.5 py-2 text-2xs font-semibold", active ? "text-brand-600" : "text-ink-500")}>
                <t.icon className="size-5" aria-hidden />
                {t.label}
              </Link>
            );
          })}
          <button type="button" onClick={() => setMore(true)} className="flex flex-col items-center gap-0.5 py-2 text-2xs font-semibold text-ink-500" aria-haspopup="dialog">
            <MoreHorizontal className="size-5" aria-hidden />
            More
          </button>
        </div>
      </nav>
      <Modal open={more} onOpenChange={setMore} title="More from FoodVerse" size="sm">
        <ul className="grid grid-cols-2 gap-2 p-4">
          {extra.map((m) => (
            <li key={m.href}>
              <Link href={m.href} onClick={() => setMore(false)} className="flex items-center gap-2.5 rounded-2xl border border-sand-200 p-3 text-sm font-semibold hover:bg-sand-50">
                <span className="grid size-9 place-items-center rounded-xl bg-brand-50 text-brand-600">
                  <m.icon className="size-4" />
                </span>
                {m.full}
              </Link>
            </li>
          ))}
        </ul>
      </Modal>
    </>
  );
}

function DataSourceNotice() {
  const { data } = useMeta();
  if (!data) return null;
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-2xs font-semibold", data.data_source.mode === "mcp" ? "bg-success-50 text-success-700" : "bg-sand-100 text-ink-600")} title={data.data_source.note}>
      <span className={cn("size-1.5 rounded-full", data.data_source.mode === "mcp" ? "bg-success-600" : "bg-ink-400")} aria-hidden />
      {data.data_source.label}
    </span>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { data: me } = useMe();
  const mounted = useMounted();
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-full focus:bg-ink-900 focus:px-4 focus:py-2 focus:text-sm focus:text-white">
        Skip to content
      </a>
      <header className="sticky top-0 z-40 border-b border-sand-200 bg-cream/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-4 px-4 sm:px-6 lg:px-8">
          <Logo />
          <span className="hidden items-center gap-1 rounded-full bg-white px-3 py-1.5 text-xs font-semibold text-ink-700 shadow-soft md:inline-flex" title={me?.profile.hostel ? `${me.profile.hostel}, SRMIST` : "SRMIST campus"}>
            <MapPin className="size-3.5 text-brand-500" aria-hidden /> SRMIST, Kattankulathur
          </span>
          <div className="ml-auto flex items-center gap-2">
            <HeaderSearch />
            <span data-tour="demo-clock" className="contents">
              <DemoClockControl />
            </span>
            <UserMenu />
          </div>
        </div>
        <div className="hidden md:block">
          <ModuleNav />
        </div>
      </header>

      <motion.main
          id="main"
          key={pathname}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28, ease: "easeOut" }}
          className="mx-auto w-full max-w-7xl flex-1 px-4 pb-28 pt-6 sm:px-6 md:pb-12 lg:px-8"
        >
          {mounted ? (
            children
          ) : (
            <div className="space-y-4" aria-busy="true" aria-label="Loading page">
              <div className="skeleton h-10 w-64 rounded-xl" />
              <div className="skeleton h-48 w-full rounded-[20px]" />
            </div>
          )}
      </motion.main>

      <footer className="mb-16 border-t border-sand-200 bg-white/60 md:mb-0">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-6 text-xs text-ink-500 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <p className="max-w-2xl">
            <span className="font-semibold text-ink-700">Concept prototype.</span> Swiggy FoodVerse is an independent student concept, not an official Swiggy product. Restaurants,
            menus, prices, ratings, availability and nutrition shown are demo data or estimates unless clearly marked live. No real orders, payments or reservations are made.
          </p>
          <DataSourceNotice />
        </div>
      </footer>
      <MobileNav />
      <Munchi />
    </div>
  );
}
