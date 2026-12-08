"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

/**
 * Demo clock: lets a presenter view FoodVerse "as if" it were a different campus time
 * (e.g. 11:45 PM). It only changes the `at` parameter sent to read endpoints; it never
 * alters stored data. `null` means live campus time.
 */
type DemoClock = { at: string | null; setAt: (v: string | null) => void; isSimulated: boolean };

const Ctx = createContext<DemoClock>({ at: null, setAt: () => {}, isSimulated: false });
const KEY = "fv-demo-clock";

export const CLOCK_PRESETS = [
  { value: null, label: "Live time" },
  { value: "08:15", label: "8:15 AM · Breakfast" },
  { value: "13:10", label: "1:10 PM · Lunch" },
  { value: "19:30", label: "7:30 PM · Dinner" },
  { value: "23:45", label: "11:45 PM · Late night" },
] as const;

export function DemoClockProvider({ children }: { children: React.ReactNode }) {
  const [at, setAtState] = useState<string | null>(null);

  useEffect(() => {
    const saved = window.localStorage.getItem(KEY);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- hydrate from storage once on mount
    if (saved && /^\d{2}:\d{2}$/.test(saved)) setAtState(saved);
  }, []);

  const setAt = useCallback((v: string | null) => {
    setAtState(v);
    if (v) window.localStorage.setItem(KEY, v);
    else window.localStorage.removeItem(KEY);
  }, []);

  const value = useMemo(() => ({ at, setAt, isSimulated: at !== null }), [at, setAt]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useDemoClock = () => useContext(Ctx);
