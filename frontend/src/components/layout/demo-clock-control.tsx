"use client";

import { Clock } from "lucide-react";
import { DropdownMenu as DM } from "radix-ui";
import { useState } from "react";
import { CLOCK_PRESETS, useDemoClock } from "@/lib/demo-clock";
import { cn, hhmmTo12 } from "@/lib/format";
import { useDiscoverContext } from "@/lib/queries";

/** Lets a presenter preview FoodVerse at another campus time. Read-only: never changes data. */
export function DemoClockControl({ className }: { className?: string }) {
  const { at, setAt, isSimulated } = useDemoClock();
  const { data: ctx } = useDiscoverContext();
  const [custom, setCustom] = useState("");

  return (
    <DM.Root>
      <DM.Trigger
        className={cn(
          "inline-flex h-9 items-center gap-1.5 rounded-full border px-3 text-[13px] font-semibold transition-colors",
          isSimulated ? "border-brand-300 bg-brand-50 text-brand-700 hover:bg-brand-100" : "border-sand-200 bg-white text-ink-700 hover:bg-sand-50",
          className,
        )}
        aria-label={isSimulated ? `Simulated campus time ${at ? hhmmTo12(at) : ""}. Change time` : "Campus time. Simulate another time"}
      >
        <Clock className="size-3.5" aria-hidden />
        <span className="tabular">{ctx?.local_time ?? (at ? hhmmTo12(at) : "—")}</span>
        {isSimulated && <span className="rounded-full bg-brand-500 px-1.5 text-2xs text-white">Sim</span>}
      </DM.Trigger>
      <DM.Portal>
        <DM.Content align="end" sideOffset={8} className="z-50 w-64 rounded-2xl border border-sand-200 bg-white p-2 shadow-lift">
          <DM.Label className="px-2 pb-1 pt-1.5 text-2xs font-semibold uppercase tracking-wider text-ink-500">Demo clock</DM.Label>
          <p className="px-2 pb-2 text-xs text-ink-500">Preview FoodVerse at another campus time. Your data is not changed.</p>
          {CLOCK_PRESETS.map((p) => (
            <DM.Item
              key={p.label}
              onSelect={() => setAt(p.value)}
              className={cn(
                "flex cursor-pointer items-center justify-between rounded-xl px-2.5 py-2 text-sm outline-none data-[highlighted]:bg-sand-50",
                at === p.value && "font-semibold text-brand-700",
              )}
            >
              {p.label}
              {at === p.value && <span className="size-1.5 rounded-full bg-brand-500" aria-hidden />}
            </DM.Item>
          ))}
          <DM.Separator className="my-1.5 h-px bg-sand-100" />
          <form
            className="flex items-center gap-2 px-2 pb-1"
            onSubmit={(e) => {
              e.preventDefault();
              if (/^\d{2}:\d{2}$/.test(custom)) setAt(custom);
            }}
          >
            <label htmlFor="custom-time" className="sr-only">
              Custom time
            </label>
            <input id="custom-time" type="time" value={custom} onChange={(e) => setCustom(e.target.value)} onKeyDown={(e) => e.stopPropagation()} className="h-9 flex-1 rounded-lg border border-sand-200 px-2 text-sm" />
            <button type="submit" className="h-9 rounded-lg bg-ink-900 px-3 text-xs font-semibold text-white disabled:opacity-40" disabled={!custom}>
              Set
            </button>
          </form>
        </DM.Content>
      </DM.Portal>
    </DM.Root>
  );
}
