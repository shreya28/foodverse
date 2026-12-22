"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ArrowUp, BookOpen, Check, Copy, History, Plus, RotateCcw, Square, Trash2, X } from "lucide-react";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { useDemoClock } from "@/lib/demo-clock";
import { type ChatMessage, greeting, type MunchiEvent, streamChat } from "@/lib/munchi";
import { cn } from "@/lib/format";
import { Markdown } from "./markdown";
import { EXPRESSIONS, type Expression, MunchiMascot } from "./mascot";
import { Tour, type TourStep } from "./tour";

const INTRO =
  "Heyyy! I'm **Munchi**! 🍓 Your snack-sized guide to FoodVerse. I can take you on a tour, explain how everything works (yes, even the techy bits), or just chat about food. What sounds yummy?";

export const STARTERS = [
  { emoji: "🍔", text: "Take me on a website tour!" },
  { emoji: "🧠", text: "Explain how Foodverse works" },
  { emoji: "💻", text: "What's the technology behind this?" },
  { emoji: "🤖", text: "Introduce me to your AI team" },
  { emoji: "🍕", text: "Show me something interesting!" },
  { emoji: "✨", text: "What makes Foodverse special?" },
  { emoji: "🔍", text: "Explain the architecture" },
  { emoji: "💬", text: "Let's just chat!" },
];

const AGENT_LABELS: Record<string, string> = {
  tour_guide: "Tour Guide",
  technical_architect: "Technical Architect",
  food_explorer: "Food Explorer",
  website_assistant: "Website Assistant",
  knowledge: "Knowledge",
  system_analyst: "System Analyst",
};

const CONV_KEY = "fv-munchi-conversation";
const MET_KEY = "fv-munchi-met";
const GREETED_KEY = "fv-munchi-greeted";

type ConversationSummary = { id: string; title: string; updated_at: string };

function asExpression(v: string): Expression {
  return (EXPRESSIONS as readonly string[]).includes(v) ? (v as Expression) : "idle";
}

export function Munchi() {
  const pathname = usePathname();
  const { at } = useDemoClock();
  const reduce = useReducedMotion() ?? false;

  const [open, setOpen] = useState(false);
  const [expression, setExpression] = useState<Expression>("idle");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [status, setStatus] = useState("");
  const [working, setWorking] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const [bubble, setBubble] = useState<{ text: string; offerTour: boolean } | null>(null);
  const [unread, setUnread] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [history, setHistory] = useState<ConversationSummary[] | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const [tourSteps, setTourSteps] = useState<TourStep[] | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Restore the open conversation for this browser tab.
  useEffect(() => {
    const saved = window.sessionStorage.getItem(CONV_KEY);
    if (saved) setConversationId(saved);
  }, []);
  useEffect(() => {
    if (conversationId) window.sessionStorage.setItem(CONV_KEY, conversationId);
    else window.sessionStorage.removeItem(CONV_KEY);
  }, [conversationId]);

  // Page-aware greeting: once per page per tab, a little after the page settles.
  useEffect(() => {
    if (open) return;
    const greeted = new Set<string>(JSON.parse(window.sessionStorage.getItem(GREETED_KEY) ?? "[]"));
    if (greeted.has(pathname)) return;
    const firstVisit = !window.localStorage.getItem(MET_KEY);
    const show = setTimeout(() => {
      setBubble(greeting(pathname, firstVisit));
      setUnread(true);
      setExpression("happy");
      greeted.add(pathname);
      window.sessionStorage.setItem(GREETED_KEY, JSON.stringify([...greeted]));
      window.localStorage.setItem(MET_KEY, "1");
    }, 1400);
    const hide = setTimeout(() => {
      setBubble((b) => (b?.offerTour ? b : null));
      setExpression("idle");
    }, 10000);
    return () => {
      clearTimeout(show);
      clearTimeout(hide);
    };
  }, [pathname, open]);

  // Doze off after a minute without activity; wake on any interaction.
  useEffect(() => {
    let t: ReturnType<typeof setTimeout>;
    const arm = () => {
      clearTimeout(t);
      setExpression((e) => (e === "sleeping" ? "idle" : e));
      t = setTimeout(() => setExpression((e) => (e === "idle" ? "sleeping" : e)), 60000);
    };
    arm();
    const evs = ["pointerdown", "keydown", "scroll"] as const;
    evs.forEach((e) => window.addEventListener(e, arm, { passive: true }));
    return () => {
      clearTimeout(t);
      evs.forEach((e) => window.removeEventListener(e, arm));
    };
  }, []);

  // Load the saved conversation when the panel opens.
  useEffect(() => {
    if (!open || !conversationId || messages.length) return;
    let cancelled = false;
    api
      .get<{ messages: ChatMessage[] }>(`/api/munchi/conversations/${conversationId}`)
      .then((r) => !cancelled && setMessages(r.messages))
      .catch(() => !cancelled && setConversationId(null));
    return () => {
      cancelled = true;
    };
  }, [open, conversationId, messages.length]);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: reduce ? "auto" : "smooth" });
  }, [messages, status, reduce]);

  const openPanel = useCallback(() => {
    setOpen(true);
    setBubble(null);
    setUnread(false);
    setExpression("listening");
    setTimeout(() => inputRef.current?.focus(), 250);
  }, []);

  const startTour = useCallback(async () => {
    setOpen(false);
    setBubble(null);
    setUnread(false);
    try {
      const r = await api.get<{ steps: TourStep[] }>("/api/munchi/tour");
      setTourSteps(r.steps);
    } catch (e) {
      setNotice(errorMessage(e));
    }
  }, []);

  const run = useCallback(
    async (body: { message?: string; regenerate?: boolean }) => {
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      setStreaming(true);
      setWorking([]);
      setStatus("Reading your message…");
      let wantsTour = false;
      const pendingId = `pending-${Date.now()}`;
      setMessages((m) => [...m, { id: pendingId, role: "assistant", content: "" }]);
      const patch = (fn: (msg: ChatMessage) => ChatMessage) => setMessages((m) => m.map((x) => (x.id === pendingId ? fn(x) : x)));
      const onEvent = (e: MunchiEvent) => {
        if (e.type === "start") setConversationId(e.conversation_id);
        else if (e.type === "status") setStatus(e.value);
        else if (e.type === "agent") {
          setWorking((w) => [...w, e.label]);
          setStatus(`${e.label} agent is on it…`);
        } else if (e.type === "expression") setExpression(asExpression(e.value));
        else if (e.type === "action" && e.value === "start_tour") wantsTour = true;
        else if (e.type === "delta") patch((x) => ({ ...x, content: x.content + e.value }));
        else if (e.type === "done") patch((x) => ({ ...x, id: e.message_id, agents: e.agents, sources: e.sources, mode: e.mode }));
        else if (e.type === "error") patch((x) => ({ ...x, content: e.value, error: true }));
      };
      try {
        await streamChat({ ...body, conversation_id: conversationId, page: pathname, at }, onEvent, ctrl.signal);
        if (wantsTour) setTimeout(startTour, 900);
      } catch (e) {
        if ((e as Error).name === "AbortError") patch((x) => ({ ...x, content: x.content || "_Stopped._" }));
        else {
          setExpression("confused");
          patch((x) => ({ ...x, content: errorMessage(e), error: true }));
        }
      } finally {
        setStreaming(false);
        setStatus("");
        setWorking([]);
        abortRef.current = null;
        setTimeout(() => setExpression((x) => (x === "talking" || x === "thinking" ? "idle" : x)), 2500);
      }
    },
    [conversationId, pathname, at, startTour],
  );

  const send = useCallback(
    (text: string) => {
      const t = text.trim();
      if (!t || streaming) return;
      setInput("");
      setMessages((m) => [...m, { id: `u-${Date.now()}`, role: "user", content: t }]);
      void run({ message: t });
    },
    [run, streaming],
  );

  const regenerate = useCallback(() => {
    if (streaming || !conversationId) return;
    setMessages((m) => (m.length && m[m.length - 1].role === "assistant" ? m.slice(0, -1) : m));
    void run({ regenerate: true });
  }, [run, streaming, conversationId]);

  const clear = useCallback(async () => {
    setConfirmClear(false);
    abortRef.current?.abort();
    if (conversationId) {
      try {
        await api.del(`/api/munchi/conversations/${conversationId}`);
      } catch (e) {
        setNotice(errorMessage(e));
        return;
      }
    }
    setConversationId(null);
    setMessages([]);
    setHistory(null);
  }, [conversationId]);

  const openHistory = useCallback(async () => {
    setHistoryOpen((h) => !h);
    try {
      setHistory(await api.get<ConversationSummary[]>("/api/munchi/conversations"));
    } catch (e) {
      setNotice(errorMessage(e));
    }
  }, []);

  const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant");

  return (
    <>
      {/* Launcher */}
      <div className="fixed bottom-20 right-3 z-50 flex flex-col items-end gap-2 md:bottom-6 md:right-6">
        <AnimatePresence>
          {bubble && !open && (
            <motion.div
              initial={reduce ? false : { opacity: 0, y: 10, scale: 0.9 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 6, scale: 0.95 }}
              className="relative max-w-[260px] rounded-2xl rounded-br-md border border-[#f6d3c0] bg-[#fff8ef] px-3.5 py-2.5 text-[13px] leading-snug text-[#4a2c2a] shadow-[0_12px_30px_-10px_rgba(120,50,30,0.35)]"
              role="status"
            >
              <button type="button" onClick={() => setBubble(null)} className="absolute -right-2 -top-2 grid size-6 place-items-center rounded-full bg-white text-[#8a6a62] shadow" aria-label="Dismiss Munchi's message">
                <X className="size-3" />
              </button>
              <Markdown text={bubble.text} />
              {bubble.offerTour && (
                <div className="mt-2 flex gap-1.5">
                  <button type="button" onClick={startTour} className="rounded-full bg-[#ff8a6b] px-3 py-1 text-xs font-bold text-white hover:bg-[#f2704f]">
                    Show me around
                  </button>
                  <button type="button" onClick={openPanel} className="rounded-full bg-[#ffeadb] px-3 py-1 text-xs font-bold text-[#9a4a30] hover:bg-[#ffdcc6]">
                    Ask a question
                  </button>
                </div>
              )}
            </motion.div>
          )}
        </AnimatePresence>
        <motion.button
          type="button"
          data-tour="munchi"
          onClick={() => (open ? setOpen(false) : openPanel())}
          initial={reduce ? false : { scale: 0, rotate: -30, y: 40 }}
          animate={{ scale: 1, rotate: 0, y: 0 }}
          transition={{ type: "spring", stiffness: 260, damping: 16, delay: reduce ? 0 : 0.6 }}
          whileHover={reduce ? undefined : { scale: 1.07, rotate: -4 }}
          whileTap={{ scale: 0.94 }}
          className="relative grid size-16 place-items-center rounded-full bg-[#fff1e4] shadow-[0_14px_30px_-10px_rgba(255,110,80,0.6)] ring-2 ring-white focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-[#ff8a6b]"
          aria-label={open ? "Close Munchi" : "Chat with Munchi, the FoodVerse companion"}
          aria-expanded={open}
        >
          <MunchiMascot expression={expression} size={58} />
          {unread && !open && <span className="absolute right-0.5 top-0.5 size-3.5 rounded-full bg-[#ff5f7e] ring-2 ring-white" aria-label="New message from Munchi" />}
        </motion.button>
      </div>

      {/* Chat panel */}
      <AnimatePresence>
        {open && (
          <motion.section
            role="dialog"
            aria-label="Chat with Munchi"
            initial={reduce ? { opacity: 0 } : { opacity: 0, y: 24, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={reduce ? { opacity: 0 } : { opacity: 0, y: 16, scale: 0.97 }}
            transition={{ type: "spring", stiffness: 320, damping: 30 }}
            className="fixed inset-x-2 bottom-2 top-16 z-[60] flex flex-col overflow-hidden rounded-[28px] border border-[#f6d3c0] bg-[#fffaf4] shadow-[0_30px_80px_-20px_rgba(120,50,30,0.45)] md:inset-x-auto md:bottom-24 md:right-6 md:top-auto md:h-[min(640px,max(calc(100dvh_-_11rem),min(480px,calc(100dvh_-_7rem))))] md:w-[400px]"
            onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
          >
            <header className="flex items-center gap-2.5 bg-gradient-to-r from-[#ffe0cc] via-[#ffd9e1] to-[#e9e1ff] px-4 py-3">
              <div className="grid size-11 place-items-center rounded-full bg-white/70">
                <MunchiMascot expression={expression} size={40} />
              </div>
              <div className="min-w-0 flex-1">
                <p className="font-display text-[15px] font-extrabold text-[#3b2320]">Munchi</p>
                <p className="truncate text-[11.5px] font-medium text-[#7a5550]" aria-live="polite">
                  {status || (streaming ? "Typing…" : "Your FoodVerse companion")}
                </p>
              </div>
              <button type="button" onClick={openHistory} className={cn("grid size-8 place-items-center rounded-full text-[#6b4a44] hover:bg-white/60", historyOpen && "bg-white/70")} aria-label="Past chats" aria-pressed={historyOpen}>
                <History className="size-4" />
              </button>
              <button type="button" onClick={() => (messages.length ? setConfirmClear(true) : undefined)} disabled={!messages.length} className="grid size-8 place-items-center rounded-full text-[#6b4a44] hover:bg-white/60 disabled:opacity-40" aria-label="Clear this chat">
                <Trash2 className="size-4" />
              </button>
              <button type="button" onClick={() => setOpen(false)} className="grid size-8 place-items-center rounded-full text-[#6b4a44] hover:bg-white/60" aria-label="Close chat">
                <X className="size-4" />
              </button>
            </header>

            {confirmClear && (
              <div className="flex items-center gap-2 border-b border-[#f6d3c0] bg-[#fff0f2] px-4 py-2 text-[12.5px] text-[#7a2e3b]">
                Delete this chat for good?
                <button type="button" onClick={clear} className="ml-auto rounded-full bg-[#ff5f7e] px-3 py-1 font-bold text-white">
                  Delete
                </button>
                <button type="button" onClick={() => setConfirmClear(false)} className="rounded-full px-2 py-1 font-semibold">
                  Keep
                </button>
              </div>
            )}

            {historyOpen && (
              <div className="max-h-56 overflow-y-auto border-b border-[#f6d3c0] bg-[#fff4ea] px-3 py-2">
                <div className="mb-1 flex items-center justify-between px-1">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-[#b0705a]">Past chats</p>
                  <button
                    type="button"
                    onClick={() => {
                      setConversationId(null);
                      setMessages([]);
                      setHistoryOpen(false);
                    }}
                    className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-1 text-[11.5px] font-bold text-[#9a4a30]"
                  >
                    <Plus className="size-3" /> New chat
                  </button>
                </div>
                {history === null ? (
                  <p className="px-1 py-2 text-xs text-[#8a6a62]">Loading…</p>
                ) : history.length === 0 ? (
                  <p className="px-1 py-2 text-xs text-[#8a6a62]">No past chats yet.</p>
                ) : (
                  <ul>
                    {history.map((c) => (
                      <li key={c.id}>
                        <button
                          type="button"
                          onClick={() => {
                            setMessages([]);
                            setConversationId(c.id);
                            setHistoryOpen(false);
                          }}
                          className={cn("w-full truncate rounded-xl px-2.5 py-1.5 text-left text-[13px] hover:bg-white", c.id === conversationId && "bg-white font-semibold")}
                        >
                          {c.title}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            <div ref={listRef} className="flex-1 space-y-3 overflow-y-auto px-4 py-4" aria-live="polite">
              <Bubble role="assistant">
                <Markdown text={INTRO} />
              </Bubble>
              {messages.length === 0 && (
                <div className="grid grid-cols-2 gap-2 pt-1">
                  {STARTERS.map((s, i) => (
                    <motion.button
                      key={s.text}
                      type="button"
                      initial={reduce ? false : { opacity: 0, y: 8 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: reduce ? 0 : 0.05 * i }}
                      onClick={() => send(s.text)}
                      className={cn(
                        "flex items-start gap-2 rounded-2xl border px-3 py-2.5 text-left text-[12.5px] font-semibold leading-snug text-[#4a2c2a] transition-transform hover:-translate-y-0.5",
                        ["border-[#ffd2bd] bg-[#ffeadb]", "border-[#ffe3a1] bg-[#fff3c9]", "border-[#d9cffd] bg-[#efeaff]", "border-[#bfe8d1] bg-[#e3f7ec]"][i % 4],
                      )}
                    >
                      <span className="text-base leading-none" aria-hidden>
                        {s.emoji}
                      </span>
                      {s.text}
                    </motion.button>
                  ))}
                </div>
              )}
              {messages.map((m) => (
                <Bubble key={m.id} role={m.role} error={m.error}>
                  {m.role === "assistant" && !m.content ? (
                    <TypingDots labels={working} />
                  ) : m.role === "assistant" ? (
                    <>
                      <Markdown text={m.content} />
                      <MessageMeta message={m} isLast={m === lastAssistant} streaming={streaming} onRegenerate={regenerate} />
                    </>
                  ) : (
                    <p className="whitespace-pre-wrap text-[14px] leading-relaxed">{m.content}</p>
                  )}
                </Bubble>
              ))}
            </div>

            {notice && (
              <p className="mx-4 mb-2 rounded-xl bg-[#fff0f2] px-3 py-2 text-xs text-[#7a2e3b]" role="alert">
                {notice}{" "}
                <button type="button" className="font-bold underline" onClick={() => setNotice(null)}>
                  OK
                </button>
              </p>
            )}

            <form
              className="flex items-end gap-2 border-t border-[#f6d3c0] bg-white/80 px-3 py-3"
              onSubmit={(e) => {
                e.preventDefault();
                send(input);
              }}
            >
              <label htmlFor="munchi-input" className="sr-only">
                Message Munchi
              </label>
              <textarea
                id="munchi-input"
                ref={inputRef}
                rows={1}
                maxLength={600}
                value={input}
                onChange={(e) => {
                  setInput(e.target.value);
                  if (!streaming) setExpression("listening");
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    send(input);
                  }
                }}
                placeholder="Ask Munchi anything about FoodVerse…"
                className="max-h-28 min-h-10 flex-1 resize-none rounded-2xl border border-[#f3d8c6] bg-[#fffaf4] px-3.5 py-2.5 text-[14px] text-[#3b2320] placeholder:text-[#b39189] focus:border-[#ff8a6b] focus:outline-none focus:ring-4 focus:ring-[#ff8a6b]/15"
              />
              {streaming ? (
                <button type="button" onClick={() => abortRef.current?.abort()} className="grid size-10 place-items-center rounded-full bg-[#4a2c2a] text-white" aria-label="Stop the answer">
                  <Square className="size-3.5 fill-current" />
                </button>
              ) : (
                <button type="submit" disabled={!input.trim()} className="grid size-10 place-items-center rounded-full bg-[#ff8a6b] text-white shadow-[0_6px_16px_-6px_rgba(255,110,80,0.9)] disabled:opacity-40" aria-label="Send">
                  <ArrowUp className="size-4" />
                </button>
              )}
            </form>
            <p className="truncate bg-white/80 px-4 pb-2 text-center text-[10.5px] text-[#a0817a]" title="Munchi explains FoodVerse from its verified guide and can make mistakes. Don't share personal details.">
              Munchi can make mistakes. Please don&apos;t share personal details.
            </p>
          </motion.section>
        )}
      </AnimatePresence>

      {tourSteps && <Tour steps={tourSteps} onClose={() => { setTourSteps(null); setExpression("celebrating"); setTimeout(() => setExpression("idle"), 2500); }} onExpression={setExpression} />}
    </>
  );
}

function Bubble({ role, error, children }: { role: "user" | "assistant"; error?: boolean; children: React.ReactNode }) {
  return (
    <div className={cn("flex", role === "user" ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "max-w-[88%] rounded-3xl px-3.5 py-2.5 text-[#3b2320]",
          role === "user" ? "rounded-br-lg bg-[#ff8a6b] text-white" : "rounded-bl-lg border border-[#f6dccb] bg-white",
          error && "border-[#ffc2cc] bg-[#fff0f2] text-[#7a2e3b]",
        )}
      >
        {children}
      </div>
    </div>
  );
}

function TypingDots({ labels }: { labels: string[] }) {
  const reduce = useReducedMotion();
  return (
    <div className="py-1">
      <div className="flex gap-1" aria-label="Munchi is thinking">
        {[0, 1, 2].map((i) => (
          <motion.span key={i} className="size-2 rounded-full bg-[#ffb59c]" animate={reduce ? undefined : { y: [0, -4, 0] }} transition={{ duration: 0.8, repeat: Infinity, delay: i * 0.15 }} />
        ))}
      </div>
      {labels.length > 0 && <p className="mt-1.5 text-[11.5px] text-[#9a7a72]">Asking {labels.join(" + ")}…</p>}
    </div>
  );
}

function MessageMeta({ message, isLast, streaming, onRegenerate }: { message: ChatMessage; isLast: boolean; streaming: boolean; onRegenerate: () => void }) {
  const [copied, setCopied] = useState(false);
  const [showSources, setShowSources] = useState(false);
  const agents = message.agents ?? [];
  const sources = message.sources ?? [];
  if (message.id.startsWith("pending")) return null;
  return (
    <div className="mt-2 border-t border-[#f8e6da] pt-1.5">
      <div className="flex flex-wrap items-center gap-1">
        {agents.map((a) => (
          <span key={a} className="rounded-full bg-[#efeaff] px-2 py-0.5 text-[10.5px] font-semibold text-[#5b47c4]">
            {AGENT_LABELS[a] ?? a}
          </span>
        ))}
        {message.mode === "offline" && <span className="rounded-full bg-[#fff3c9] px-2 py-0.5 text-[10.5px] font-semibold text-[#8a6a10]">Guide mode</span>}
        <span className="ml-auto" />
        {sources.length > 0 && (
          <button type="button" onClick={() => setShowSources((s) => !s)} className="inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[11px] font-semibold text-[#8a6a62] hover:bg-[#fff1e6]" aria-expanded={showSources}>
            <BookOpen className="size-3" /> {sources.length}
          </button>
        )}
        <button
          type="button"
          onClick={() => {
            void navigator.clipboard?.writeText(message.content);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          }}
          className="grid size-6 place-items-center rounded-full text-[#8a6a62] hover:bg-[#fff1e6]"
          aria-label="Copy answer"
        >
          {copied ? <Check className="size-3" /> : <Copy className="size-3" />}
        </button>
        {isLast && !streaming && (
          <button type="button" onClick={onRegenerate} className="grid size-6 place-items-center rounded-full text-[#8a6a62] hover:bg-[#fff1e6]" aria-label="Regenerate answer">
            <RotateCcw className="size-3" />
          </button>
        )}
      </div>
      {showSources && (
        <ol className="mt-1.5 space-y-0.5 text-[11.5px] text-[#7a5a52]">
          {sources.map((s) => (
            <li key={s.ref}>
              <span className="font-bold text-[#5b47c4]">[{s.ref}]</span> {s.title}
              {s.heading && s.heading !== s.title ? ` · ${s.heading}` : ""}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
