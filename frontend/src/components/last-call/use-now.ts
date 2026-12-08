"use client";

import { useEffect, useState } from "react";

/** Current time, refreshed on a slow interval (not a continuous animation). */
export function useNow(intervalMs = 30_000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), intervalMs);
    return () => window.clearInterval(t);
  }, [intervalMs]);
  return now;
}

export function countdownLabel(targetIso: string, now: number) {
  const mins = Math.round((new Date(targetIso).getTime() - now) / 60000);
  if (mins <= 0) return "Closed";
  if (mins < 60) return `${mins} min left`;
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return m ? `${h} h ${m} min left` : `${h} h left`;
}

export function minutesUntil(targetIso: string, now: number) {
  return Math.round((new Date(targetIso).getTime() - now) / 60000);
}
