"use client";

import { ChevronLeft, ChevronRight, Pencil, Receipt, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { CATEGORY_LABELS, cn, dateLabel, rupees, timeLabel } from "@/lib/format";
import type { Expense, ExpenseCategory } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Chip, EmptyState, ErrorState, Skeleton } from "@/components/ui/primitives";
import { errorMessage } from "@/lib/api";
import { CATEGORIES, CATEGORY_COLORS, useExpenses } from "./pocket-api";

const SOURCE_LABELS: Record<string, string> = { manual: "Added by you", crave_ai: "Logged from Crave AI", discover: "Logged from 24/7", last_call: "Last Call reservation", experience: "Experience booking", seed: "Demo data" };
const PAGE_SIZE = 10;

export function ExpenseList({ onEdit, onAdd }: { onEdit: (e: Expense) => void; onAdd: () => void }) {
  const [category, setCategory] = useState<ExpenseCategory | null>(null);
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);

  // Debounce the search box so we don't query on every keystroke.
  useEffect(() => {
    const t = setTimeout(() => {
      setQ(search.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [search]);

  const { data, isLoading, isFetching, error, refetch } = useExpenses({ category, q, page, pageSize: PAGE_SIZE });
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div>
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative sm:w-64">
          <label htmlFor="expense-search" className="sr-only">
            Search expense notes
          </label>
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-400" aria-hidden />
          <input
            id="expense-search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            maxLength={60}
            placeholder="Search notes…"
            className="h-10 w-full rounded-full border border-sand-200 bg-white pl-9 pr-3 text-sm placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-500/15"
          />
        </div>
        <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1 scrollbar-none" role="group" aria-label="Filter by category">
          <Chip selected={category === null} onClick={() => (setCategory(null), setPage(1))}>
            All
          </Chip>
          {CATEGORIES.map((c) => (
            <Chip key={c} selected={category === c} onClick={() => (setCategory(c), setPage(1))} icon={<span className="size-2 rounded-full" style={{ background: CATEGORY_COLORS[c] }} aria-hidden />}>
              {CATEGORY_LABELS[c]}
            </Chip>
          ))}
        </div>
      </div>

      {error ? (
        <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />
      ) : isLoading || !data ? (
        <div className="space-y-2">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-16" />
          ))}
        </div>
      ) : data.expenses.length === 0 ? (
        <EmptyState
          icon={<Receipt className="size-6" />}
          title={q || category ? "No matching expenses" : "No expenses yet"}
          description={q || category ? "Try another search or category." : "Add what you spend on food, or pick a dish in Crave AI to log it automatically."}
          action={
            <Button size="sm" onClick={onAdd}>
              Add expense
            </Button>
          }
        />
      ) : (
        <>
          <ul className={cn("divide-y divide-sand-100 rounded-2xl border border-sand-200 bg-white transition-opacity", isFetching && "opacity-70")} aria-busy={isFetching}>
            {data.expenses.map((e) => (
              <li key={e.id}>
                <button type="button" onClick={() => onEdit(e)} className="group flex w-full items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-sand-50" aria-label={`Edit ${rupees(e.amount)} ${CATEGORY_LABELS[e.category]} expense${e.note ? `, ${e.note}` : ""}`}>
                  <span className="grid size-9 shrink-0 place-items-center rounded-xl text-white" style={{ background: CATEGORY_COLORS[e.category] }} aria-hidden>
                    <Receipt className="size-4" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-semibold">{e.note || CATEGORY_LABELS[e.category]}</span>
                    <span className="block truncate text-xs text-ink-500">
                      {CATEGORY_LABELS[e.category]} · {dateLabel(e.spent_at)}, {timeLabel(e.spent_at)} · {SOURCE_LABELS[e.source] ?? e.source}
                    </span>
                  </span>
                  <span className="font-display text-[15px] font-bold tabular">{rupees(e.amount, true)}</span>
                  <Pencil className="size-3.5 text-ink-300 transition-colors group-hover:text-ink-700" aria-hidden />
                </button>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex items-center justify-between text-xs text-ink-500">
            <span>
              {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, data.total)} of {data.total}
            </span>
            <div className="flex items-center gap-1">
              <Button variant="outline" size="icon-sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} aria-label="Previous page">
                <ChevronLeft className="size-4" />
              </Button>
              <span className="px-2 tabular">
                Page {page} of {pages}
              </span>
              <Button variant="outline" size="icon-sm" disabled={page >= pages} onClick={() => setPage((p) => p + 1)} aria-label="Next page">
                <ChevronRight className="size-4" />
              </Button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
