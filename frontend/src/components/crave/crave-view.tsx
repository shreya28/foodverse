"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowUp, Bookmark, BookmarkCheck, Bot, Cpu, History, MessageSquarePlus, Sparkles, Trash2, Wallet } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { FoodDetailModal } from "@/components/food/food-detail";
import { Button, ButtonLink } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { Badge, Card, EmptyState, ErrorState, Skeleton } from "@/components/ui/primitives";
import { api, errorMessage } from "@/lib/api";
import { useDemoClock } from "@/lib/demo-clock";
import { cn, dateLabel, label, rupees } from "@/lib/format";
import { useMeta } from "@/lib/queries";
import type { ChatMessage, Conversation } from "@/lib/types";
import { LiveSection } from "@/components/live/live-dishes";
import { RecCard } from "./rec-card";

const EXAMPLES = [
  "I want something spicy, under ₹150, and preferably not too unhealthy.",
  "High-protein dinner under ₹200",
  "Something like my favourites but cheaper",
  "Light veg breakfast before an 8 AM class",
  "Cheap late-night snack, I have ₹80 left",
];

const EXCLUDE_LABELS: Record<string, string> = {
  price: "over your price cap",
  diet: "outside your diet",
  allergy: "contain your allergens",
  dislike: "include dislikes",
  closed: "closed right now",
  not_spicy: "not spicy enough",
  too_spicy: "too spicy",
  not_matching: "didn't match the request",
};

type ConvDetail = { conversation: Conversation; messages: ChatMessage[] };
type SendResult = { conversation: Conversation; user_message: ChatMessage; assistant_message: ChatMessage };

function TypingIndicator() {
  return (
    <div className="flex items-center gap-2" role="status" aria-label="Crave AI is thinking">
      <span className="grid size-8 place-items-center rounded-full bg-brand-500 text-white">
        <Sparkles className="size-4" />
      </span>
      <div className="flex items-center gap-1 rounded-2xl rounded-tl-md bg-white px-4 py-3 shadow-soft">
        {[0, 1, 2].map((i) => (
          <motion.span key={i} className="size-1.5 rounded-full bg-ink-400" animate={{ opacity: [0.3, 1, 0.3] }} transition={{ duration: 1, repeat: Infinity, delay: i * 0.15 }} />
        ))}
        <span className="ml-2 text-xs text-ink-500">Checking what&apos;s open, your budget and Food DNA…</span>
      </div>
    </div>
  );
}

function AssistantMessage({ m, onOpen, onSend, onChanged, last }: { m: ChatMessage; onOpen: (id: string) => void; onSend: (t: string) => void; onChanged: () => void; last: boolean }) {
  const meta = m.meta;
  const excluded = meta ? Object.entries(meta.pipeline.excluded).filter(([, n]) => n > 0) : [];
  return (
    <div className="flex gap-2.5">
      <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-brand-500 text-white" aria-hidden>
        <Sparkles className="size-4" />
      </span>
      <div className="min-w-0 flex-1 space-y-3">
        <div className="rounded-2xl rounded-tl-md bg-white px-4 py-3 shadow-soft">
          {meta && meta.chips.length > 0 && (
            <div className="mb-2 flex flex-wrap gap-1.5" aria-label="What I understood">
              {meta.chips.map((c) => (
                <Badge key={c} tone="brand">
                  {c}
                </Badge>
              ))}
            </div>
          )}
          <p className="whitespace-pre-line text-sm leading-relaxed text-ink-800">{m.content}</p>
          {meta && (
            <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-2xs text-ink-500">
              <span className="inline-flex items-center gap-1">
                {meta.engine === "llm" ? <Bot className="size-3" /> : <Cpu className="size-3" />}
                {meta.engine === "llm" ? "AI-understood request" : "Rule-based engine"}
              </span>
              <span>
                Checked {meta.pipeline.considered} dishes
                {excluded.length > 0 && <> · {excluded.map(([k, n]) => `${n} ${EXCLUDE_LABELS[k] ?? label({}, k).toLowerCase()}`).join(", ")}</>}
              </span>
              {meta.price_cap != null && (
                <span className="inline-flex items-center gap-1">
                  <Wallet className="size-3" /> Cap {rupees(meta.price_cap)} {meta.price_cap_source === "pocket" ? "(from Pocket)" : meta.price_cap_source === "food_dna" ? "(from Food DNA)" : "(you asked)"}
                </span>
              )}
            </p>
          )}
          {meta?.ai_notice && <p className="mt-2 rounded-lg bg-sand-100 px-2.5 py-1.5 text-2xs text-ink-600">{meta.ai_notice}</p>}
        </div>
        {m.recommendations && m.recommendations.length > 0 && (
          <motion.div className="space-y-2.5" initial="hidden" animate="show" variants={{ hidden: {}, show: { transition: { staggerChildren: 0.07 } } }}>
            {m.recommendations.map((r, i) => (
              <motion.div key={r.recommendation_id ?? r.id} variants={{ hidden: { opacity: 0, y: 10 }, show: { opacity: 1, y: 0, transition: { duration: 0.28, ease: "easeOut" } } }}>
                <RecCard item={r} rank={i + 1} onOpen={onOpen} onChanged={onChanged} />
              </motion.div>
            ))}
          </motion.div>
        )}
        {meta?.live && <LiveSection live={meta.live} />}
        {last && meta && meta.follow_ups.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {meta.follow_ups.map((f) => (
              <button key={f} type="button" onClick={() => onSend(f)} className="rounded-full border border-brand-200 bg-brand-50 px-3 py-1.5 text-xs font-semibold text-brand-700 transition-colors hover:bg-brand-100">
                {f}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function ConversationList({ activeId, onPick, onNew }: { activeId: string | null; onPick: (id: string) => void; onNew: () => void }) {
  const qc = useQueryClient();
  const [savedOnly, setSavedOnly] = useState(false);
  const { data, isLoading } = useQuery({ queryKey: ["crave-convs", savedOnly], queryFn: () => api.get<{ conversations: Conversation[] }>("/api/crave/conversations", { saved_only: savedOnly }).then((r) => r.conversations) });
  const toggleSave = useMutation({
    mutationFn: (c: Conversation) => api.patch(`/api/crave/conversations/${c.id}`, { is_saved: !c.is_saved }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["crave-convs"] }),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.del(`/api/crave/conversations/${id}`),
    onSuccess: (_d, id) => {
      qc.invalidateQueries({ queryKey: ["crave-convs"] });
      toast.success("Conversation deleted");
      if (id === activeId) onNew();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const [confirmDelete, setConfirmDelete] = useState<Conversation | null>(null);

  return (
    <div className="flex h-full flex-col">
      <Button onClick={onNew} className="w-full">
        <MessageSquarePlus className="size-4" /> New craving
      </Button>
      <div className="mt-4 flex gap-1 rounded-full bg-sand-100 p-1 text-xs font-semibold">
        {[false, true].map((s) => (
          <button key={String(s)} type="button" onClick={() => setSavedOnly(s)} aria-pressed={savedOnly === s} className={cn("flex-1 rounded-full py-1.5 transition-colors", savedOnly === s ? "bg-white shadow-soft" : "text-ink-500")}>
            {s ? "Saved" : "Recent"}
          </button>
        ))}
      </div>
      <ul className="mt-3 flex-1 space-y-1 overflow-y-auto">
        {isLoading && [0, 1, 2].map((i) => <Skeleton key={i} className="h-14" />)}
        {data?.length === 0 && <li className="px-2 py-6 text-center text-xs text-ink-500">{savedOnly ? "Save a conversation to find it here." : "Your cravings will show up here."}</li>}
        {data?.map((c) => (
          <li key={c.id} className="group relative">
            <button type="button" onClick={() => onPick(c.id)} aria-current={c.id === activeId ? "true" : undefined} className={cn("w-full rounded-xl px-3 py-2.5 pr-16 text-left transition-colors", c.id === activeId ? "bg-white shadow-soft" : "hover:bg-white/70")}>
              <span className="block truncate text-sm font-semibold">{c.title}</span>
              <span className="block text-2xs text-ink-500">{dateLabel(c.updated_at, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}</span>
            </button>
            <div className="absolute right-1.5 top-1/2 flex -translate-y-1/2 gap-0.5 opacity-100 transition-opacity lg:opacity-0 lg:group-focus-within:opacity-100 lg:group-hover:opacity-100">
              <button type="button" onClick={() => toggleSave.mutate(c)} className="grid size-7 place-items-center rounded-lg text-ink-500 hover:bg-sand-100" aria-label={c.is_saved ? "Unsave conversation" : "Save conversation"}>
                {c.is_saved ? <BookmarkCheck className="size-3.5 text-brand-600" /> : <Bookmark className="size-3.5" />}
              </button>
              <button type="button" onClick={() => setConfirmDelete(c)} className="grid size-7 place-items-center rounded-lg text-ink-500 hover:bg-danger-50 hover:text-danger-600" aria-label="Delete conversation">
                <Trash2 className="size-3.5" />
              </button>
            </div>
          </li>
        ))}
      </ul>
      <Modal open={!!confirmDelete} onOpenChange={(o) => !o && setConfirmDelete(null)} title="Delete this conversation?" description="Its messages are removed. Choices already logged in Pocket stay." size="sm">
        <div className="flex justify-end gap-2 p-6">
          <Button variant="ghost" onClick={() => setConfirmDelete(null)}>
            Keep it
          </Button>
          <Button
            variant="danger"
            loading={remove.isPending}
            onClick={() => {
              if (confirmDelete) remove.mutate(confirmDelete.id, { onSettled: () => setConfirmDelete(null) });
            }}
          >
            Delete
          </Button>
        </div>
      </Modal>
    </div>
  );
}

function ContextPanel({ last }: { last?: ChatMessage }) {
  const { data: meta } = useMeta();
  const ctx = last?.meta?.context;
  return (
    <div className="space-y-4">
      <Card className="p-4">
        <h2 className="text-sm font-bold">What Crave AI considers</h2>
        <p className="mt-1 text-xs text-ink-500">Hard rules first (diet, allergies, budget cap). Then a match score.</p>
        <ul className="mt-3 space-y-2 text-xs">
          {[
            ["Taste (Food DNA)", 35],
            ["Budget fit (Pocket)", 25],
            ["Open right now", 20],
            ["Nutrition goal", 20],
          ].map(([l, w]) => (
            <li key={l as string}>
              <div className="mb-1 flex justify-between">
                <span>{l}</span>
                <span className="font-semibold tabular">{w}%</span>
              </div>
              <div className="h-1.5 rounded-full bg-sand-100">
                <div className="h-full rounded-full bg-brand-500" style={{ width: `${w}%` }} />
              </div>
            </li>
          ))}
        </ul>
      </Card>
      {ctx && (
        <Card className="p-4">
          <h2 className="text-sm font-bold">Your context, last answer</h2>
          <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2.5 text-xs">
            <dt className="text-ink-500">Time</dt>
            <dd className="font-semibold">
              {ctx.local_time} · {ctx.slot_label}
            </dd>
            <dt className="text-ink-500">Left today</dt>
            <dd className="font-semibold tabular">{ctx.remaining_today != null ? rupees(Math.max(0, ctx.remaining_today)) : ctx.has_budget ? "—" : "No budget set"}</dd>
            <dt className="text-ink-500">Left this month</dt>
            <dd className="font-semibold tabular">{ctx.remaining_month != null ? rupees(ctx.remaining_month) : "—"}</dd>
            <dt className="text-ink-500">Diet</dt>
            <dd className="font-semibold">{label({ any: "No restriction" }, ctx.diet_type)}</dd>
            <dt className="text-ink-500">Avoiding</dt>
            <dd className="font-semibold">{ctx.allergies.length ? ctx.allergies.join(", ") : "Nothing"}</dd>
            <dt className="text-ink-500">Nutrition goal</dt>
            <dd className="font-semibold">{label({}, ctx.nutrition_priority)}</dd>
          </dl>
        </Card>
      )}
      <Card className="p-4 text-xs text-ink-500">
        <p className="flex items-center gap-1.5 font-semibold text-ink-800">
          {meta?.ai.enabled ? <Bot className="size-3.5" /> : <Cpu className="size-3.5" />}
          {meta?.ai.enabled ? `AI understanding on (${meta.ai.provider})` : "Rule-based mode"}
        </p>
        <p className="mt-1">
          {meta?.ai.enabled
            ? "An LLM reads your request. Dishes, prices and availability always come from data, never from the model."
            : "No AI key is configured, so requests are understood by deterministic rules. Results come from the same data."}
        </p>
        {meta?.ai.notice && <p className="mt-2">{meta.ai.notice}</p>}
        <p className="mt-2">
          {meta?.data_source.mode === "mcp"
            ? "Live Swiggy + demo data. Results marked Powered by Swiggy use Swiggy's live prices and delivery times; everything else is demo data."
            : `${meta?.data_source.label ?? "Demo data"}. Prices and availability are demo data.`}
        </p>
      </Card>
    </div>
  );
}

export function CraveView() {
  const qc = useQueryClient();
  const router = useRouter();
  const params = useSearchParams();
  const { at } = useDemoClock();
  const [activeId, setActiveId] = useState<string | null>(params.get("c"));
  const [input, setInput] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [openItem, setOpenItem] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const autoSent = useRef(false);

  const conv = useQuery({
    queryKey: ["crave-conv", activeId],
    queryFn: () => api.get<ConvDetail>(`/api/crave/conversations/${activeId}`, { at }),
    enabled: !!activeId,
  });
  const messages = conv.data?.messages ?? [];

  const send = useMutation({
    mutationFn: async (content: string) => {
      let id = activeId;
      if (!id) {
        const { conversation } = await api.post<{ conversation: Conversation }>("/api/crave/conversations");
        id = conversation.id;
        qc.setQueryData<ConvDetail>(["crave-conv", id], { conversation, messages: [] });
        setActiveId(id);
      }
      const res = await api.post<SendResult>(`/api/crave/conversations/${id}/messages`, { content, at });
      return { id, res };
    },
    onMutate: (content) => setPending(content),
    onSuccess: ({ id, res }) => {
      qc.setQueryData<ConvDetail>(["crave-conv", id], (old) => ({ conversation: res.conversation, messages: [...(old?.messages ?? []), res.user_message, res.assistant_message] }));
      qc.invalidateQueries({ queryKey: ["crave-convs"] });
      router.replace(`/crave-ai?c=${id}`, { scroll: false });
    },
    onError: (e, content) => {
      toast.error(errorMessage(e));
      setInput(content);
    },
    onSettled: () => setPending(null),
  });

  function submit(text: string) {
    const t = text.trim();
    if (t.length < 2 || send.isPending) return;
    setInput("");
    send.mutate(t);
  }

  // Arriving with ?q= (from home or a dish) starts a fresh conversation once.
  useEffect(() => {
    const q = params.get("q");
    if (q && !autoSent.current) {
      autoSent.current = true;
      send.mutate(q);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- run once per arrival
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "end" });
  }, [messages.length, pending]);

  function newChat() {
    setActiveId(null);
    setHistoryOpen(false);
    router.replace("/crave-ai", { scroll: false });
    inputRef.current?.focus();
  }

  const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant");
  const empty = !activeId && !pending;

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[240px_minmax(0,1fr)] xl:grid-cols-[240px_minmax(0,1fr)_280px]">
      <aside className="hidden lg:block" aria-label="Conversations">
        <div className="sticky top-36 h-[calc(100dvh-11rem)]">
          <ConversationList activeId={activeId} onPick={(id) => { setActiveId(id); router.replace(`/crave-ai?c=${id}`, { scroll: false }); }} onNew={newChat} />
        </div>
      </aside>

      <section className="flex min-h-[calc(100dvh-14rem)] min-w-0 flex-col" aria-label="Crave AI chat">
        <div className="mb-4 flex items-center justify-between gap-3">
          <div>
            <p className="text-2xs font-semibold uppercase tracking-[0.14em] text-brand-600">Crave AI</p>
            <h1 className="font-display text-2xl font-extrabold sm:text-3xl">{conv.data?.conversation.title && !empty ? conv.data.conversation.title : "What are you craving?"}</h1>
          </div>
          <div className="flex gap-2">
            <ButtonLink href="/crave-ai/agents" variant="secondary" size="sm">
              <Bot className="size-4" /> Agent mode
            </ButtonLink>
            <div className="flex gap-2 lg:hidden">
            <Button variant="outline" size="icon" onClick={() => setHistoryOpen(true)} aria-label="Conversation history">
              <History className="size-4" />
            </Button>
            <Button variant="outline" size="icon" onClick={newChat} aria-label="New craving">
              <MessageSquarePlus className="size-4" />
            </Button>
            </div>
          </div>
        </div>

        <div className="flex-1 space-y-6 rounded-[24px] bg-sand-50/70 p-3 sm:p-5" aria-live="polite">
          {empty && (
            <EmptyState
              className="border-none bg-transparent py-8"
              icon={<Sparkles className="size-6" />}
              title="Describe it like you'd tell a friend"
              description="Mention a taste, a budget or a goal. Crave AI checks what's open near SRMIST, your Food DNA and your Pocket budget."
              action={
                <div className="flex max-w-xl flex-wrap justify-center gap-2">
                  {EXAMPLES.map((e) => (
                    <button key={e} type="button" onClick={() => submit(e)} className="rounded-full border border-sand-200 bg-white px-3.5 py-2 text-left text-xs font-medium text-ink-700 shadow-soft transition-colors hover:border-brand-300 hover:bg-brand-50">
                      {e}
                    </button>
                  ))}
                </div>
              }
            />
          )}
          {activeId && conv.isLoading && !pending && <Skeleton className="h-40" />}
          {conv.error && <ErrorState message={errorMessage(conv.error)} onRetry={() => conv.refetch()} />}
          <AnimatePresence initial={false}>
            {messages.map((m, i) =>
              m.role === "user" ? (
                <motion.div key={m.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.22 }} className="flex justify-end">
                  <p className="max-w-[85%] rounded-2xl rounded-tr-md bg-ink-900 px-4 py-2.5 text-sm text-white">{m.content}</p>
                </motion.div>
              ) : (
                <motion.div key={m.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.28 }}>
                  <AssistantMessage m={m} onOpen={setOpenItem} onSend={submit} onChanged={() => conv.refetch()} last={i === messages.length - 1 && !pending} />
                </motion.div>
              ),
            )}
          </AnimatePresence>
          {pending && (
            <>
              <div className="flex justify-end">
                <p className="max-w-[85%] rounded-2xl rounded-tr-md bg-ink-900 px-4 py-2.5 text-sm text-white">{pending}</p>
              </div>
              <TypingIndicator />
            </>
          )}
          <div ref={endRef} />
        </div>

        <div className="sticky bottom-20 mt-4 md:bottom-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submit(input);
            }}
            className="flex items-end gap-2 rounded-[24px] border border-sand-200 bg-white p-2 shadow-lift focus-within:border-brand-500 focus-within:ring-4 focus-within:ring-brand-500/15"
          >
          <label htmlFor="crave-input" className="sr-only">
            Describe your craving
          </label>
          <textarea
            id="crave-input"
            ref={inputRef}
            rows={1}
            value={input}
            maxLength={500}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit(input);
              }
            }}
            placeholder="e.g. something spicy under ₹150, not too unhealthy"
            className="max-h-32 min-h-11 flex-1 resize-none bg-transparent px-3 py-2.5 text-sm placeholder:text-ink-400 focus:outline-none"
          />
          <Button type="submit" size="icon" disabled={input.trim().length < 2} loading={send.isPending} aria-label="Send">
            {!send.isPending && <ArrowUp className="size-4" />}
          </Button>
          </form>
          <AiNotice />
        </div>
      </section>

      <aside className="hidden xl:block" aria-label="How recommendations work">
        <div className="sticky top-36">
          <ContextPanel last={lastAssistant} />
        </div>
      </aside>

      <Modal open={historyOpen} onOpenChange={setHistoryOpen} title="Your cravings" size="sm">
        <div className="h-[60dvh] p-4">
          <ConversationList
            activeId={activeId}
            onPick={(id) => {
              setActiveId(id);
              setHistoryOpen(false);
              router.replace(`/crave-ai?c=${id}`, { scroll: false });
            }}
            onNew={newChat}
          />
        </div>
      </Modal>
      <FoodDetailModal id={openItem} onClose={() => setOpenItem(null)} />
    </div>
  );
}

/** Privacy notice under the chat input: shown only when an external AI provider is configured. */
function AiNotice() {
  const { data: meta } = useMeta();
  if (!meta?.ai.notice) return null;
  return <p className="mt-1.5 rounded-xl bg-sand-50 px-3 py-1 text-center text-[11px] leading-snug text-ink-500">{meta.ai.notice}</p>;
}
