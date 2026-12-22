"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ChevronLeft, ChevronRight, Pause, Play, X } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useMemo, useState } from "react";
import { type Expression, MunchiMascot } from "./mascot";

export type TourStep = { target: string; title: string; body: string; expression?: string; path?: string };

const AUTO_MS = 7000;

function visibleElement(target: string): HTMLElement | null {
  for (const el of Array.from(document.querySelectorAll<HTMLElement>(`[data-tour="${target}"]`))) {
    const node = (el.getBoundingClientRect().width === 0 && el.firstElementChild instanceof HTMLElement ? el.firstElementChild : el) as HTMLElement;
    const r = node.getBoundingClientRect();
    const style = window.getComputedStyle(node);
    if (r.width > 0 && r.height > 0 && style.visibility !== "hidden" && style.display !== "none") return node;
  }
  return null;
}

/** Highlights real elements of the page one by one. Steps whose element is not on screen (for example the
 * desktop search box on a phone) are skipped. Esc closes; arrow keys move; space pauses. */
export function Tour({ steps, onClose, onExpression }: { steps: TourStep[]; onClose: () => void; onExpression?: (e: Expression) => void }) {
  const reduce = useReducedMotion() ?? false;
  const usable = useMemo(() => steps.filter((s) => visibleElement(s.target)), [steps]);
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(reduce);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const step = usable[index];

  const measure = useCallback(() => {
    if (!step) return;
    const el = visibleElement(step.target);
    setRect(el ? el.getBoundingClientRect() : null);
  }, [step]);

  useLayoutEffect(() => {
    if (!step) return;
    const el = visibleElement(step.target);
    el?.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
    const frame = requestAnimationFrame(measure);
    const t = setTimeout(measure, 350);
    onExpression?.((step.expression as Expression) ?? "talking");
    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(t);
    };
  }, [step, measure, reduce, onExpression]);

  useEffect(() => {
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [measure]);

  const next = useCallback(() => (index + 1 >= usable.length ? onClose() : setIndex(index + 1)), [index, usable.length, onClose]);
  const prev = useCallback(() => setIndex((i) => Math.max(0, i - 1)), []);

  useEffect(() => {
    if (paused || !step) return;
    const t = setTimeout(next, AUTO_MS);
    return () => clearTimeout(t);
  }, [paused, step, next]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      else if (e.key === "ArrowRight") next();
      else if (e.key === "ArrowLeft") prev();
      else if (e.key === " " && (e.target as HTMLElement)?.tagName !== "BUTTON") {
        e.preventDefault();
        setPaused((p) => !p);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [next, prev, onClose]);

  useEffect(() => {
    if (!usable.length) onClose();
  }, [usable.length, onClose]);

  if (!step) return null;

  const pad = 8;
  const vw = typeof window !== "undefined" ? window.innerWidth : 1024;
  const vh = typeof window !== "undefined" ? window.innerHeight : 768;
  const cardW = Math.min(320, vw - 24);
  const below = rect ? rect.bottom + 180 < vh : true;
  const cardTop = rect ? (below ? rect.bottom + pad + 10 : Math.max(12, rect.top - pad - 10 - 176)) : vh / 2 - 90;
  const cardLeft = rect ? Math.min(Math.max(12, rect.left + rect.width / 2 - cardW / 2), vw - cardW - 12) : vw / 2 - cardW / 2;

  return (
    <div className="fixed inset-0 z-[70]" role="dialog" aria-modal="true" aria-label="FoodVerse guided tour">
      <button type="button" className="absolute inset-0 cursor-default" aria-label="Close tour" onClick={onClose} />
      {rect && (
        <motion.div
          className="pointer-events-none absolute rounded-2xl ring-4 ring-[#ff8a6b]"
          style={{ boxShadow: "0 0 0 9999px rgba(43, 24, 20, 0.55)" }}
          initial={false}
          animate={{ top: rect.top - pad, left: rect.left - pad, width: rect.width + pad * 2, height: rect.height + pad * 2 }}
          transition={reduce ? { duration: 0 } : { type: "spring", stiffness: 260, damping: 30 }}
        />
      )}
      <AnimatePresence mode="wait">
        <motion.div
          key={index}
          className="absolute rounded-3xl border border-[#f6d3c0] bg-[#fff8ef] p-4 shadow-[0_18px_50px_-12px_rgba(120,50,30,0.45)]"
          style={{ top: cardTop, left: cardLeft, width: cardW }}
          initial={reduce ? false : { opacity: 0, y: 8, scale: 0.97 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={reduce ? undefined : { opacity: 0, y: -6 }}
          transition={{ duration: 0.22 }}
          aria-live="polite"
        >
          <div className="flex items-start gap-3">
            <MunchiMascot expression={(step.expression as Expression) ?? "talking"} size={52} className="shrink-0" />
            <div className="min-w-0">
              <p className="text-[11px] font-bold uppercase tracking-wider text-[#e2553b]">
                Step {index + 1} of {usable.length}
              </p>
              <p className="font-display text-[15px] font-extrabold text-[#3b2320]">{step.title}</p>
              <p className="mt-1 text-[13px] leading-relaxed text-[#5b3f3a]">{step.body}</p>
            </div>
          </div>
          {!paused && !reduce && (
            <motion.div key={`bar-${index}`} className="mt-3 h-1 rounded-full bg-[#ff8a6b]" initial={{ width: "0%" }} animate={{ width: "100%" }} transition={{ duration: AUTO_MS / 1000, ease: "linear" }} />
          )}
          <div className="mt-3 flex items-center gap-1.5">
            <button type="button" onClick={onClose} className="rounded-full px-3 py-1.5 text-xs font-semibold text-[#8a6a62] hover:bg-[#ffeadb]">
              Skip tour
            </button>
            <span className="ml-auto" />
            <button type="button" onClick={() => setPaused((p) => !p)} className="grid size-8 place-items-center rounded-full text-[#5b3f3a] hover:bg-[#ffeadb]" aria-label={paused ? "Resume tour" : "Pause tour"}>
              {paused ? <Play className="size-4" /> : <Pause className="size-4" />}
            </button>
            <button type="button" onClick={prev} disabled={index === 0} className="grid size-8 place-items-center rounded-full text-[#5b3f3a] hover:bg-[#ffeadb] disabled:opacity-40" aria-label="Previous step">
              <ChevronLeft className="size-4" />
            </button>
            <button type="button" onClick={next} className="inline-flex items-center gap-1 rounded-full bg-[#ff8a6b] px-3.5 py-1.5 text-xs font-bold text-white shadow-[0_6px_16px_-6px_rgba(255,110,80,0.8)] hover:bg-[#f2704f]">
              {index + 1 >= usable.length ? "Finish" : "Next"} <ChevronRight className="size-3.5" />
            </button>
          </div>
          <button type="button" onClick={onClose} className="absolute right-2.5 top-2.5 grid size-7 place-items-center rounded-full text-[#8a6a62] hover:bg-[#ffeadb]" aria-label="Close tour">
            <X className="size-3.5" />
          </button>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
