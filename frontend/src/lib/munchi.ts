/** Munchi client: streaming chat over server-sent events, plus page-aware greetings. */

import { ApiError } from "./api";

export type MunchiEvent =
  | { type: "start"; conversation_id: string }
  | { type: "status"; value: string }
  | { type: "agent"; value: string; label: string }
  | { type: "expression"; value: string }
  | { type: "action"; value: "start_tour" }
  | { type: "delta"; value: string }
  | { type: "done"; message_id: string; agents: string[]; sources: Source[]; mode: "ai" | "offline"; actions: { type: string }[] }
  | { type: "error"; value: string };

export type Source = { ref: number; title: string; heading: string };

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  agents?: string[];
  sources?: Source[];
  mode?: "ai" | "offline" | null;
  error?: boolean;
};

export type ChatRequest = { message?: string; conversation_id?: string | null; page?: string; at?: string | null; regenerate?: boolean };

/** POST a message and call onEvent for every server-sent event until the stream ends. */
export async function streamChat(body: ChatRequest, onEvent: (e: MunchiEvent) => void, signal?: AbortSignal): Promise<void> {
  let res: Response;
  try {
    res = await fetch("/api/munchi/chat", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(body),
      cache: "no-store",
      signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "network_error", "Can't reach FoodVerse right now. Check your connection and try again.");
  }
  if (!res.ok || !res.body) {
    let err: { code?: string; message?: string } | undefined;
    try {
      err = ((await res.json()) as { error?: { code?: string; message?: string } }).error;
    } catch {
      /* not JSON */
    }
    if (res.status === 401 && typeof window !== "undefined") {
      // Full navigation on purpose (as in api.ts): drops all cached private data from memory.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname)}`);
    }
    throw new ApiError(res.status, err?.code ?? "http_error", err?.message ?? "Munchi couldn't answer just now. Please try again.");
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut: number;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const chunk = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      for (const line of chunk.split("\n")) {
        if (!line.startsWith("data:")) continue;
        try {
          onEvent(JSON.parse(line.slice(5).trim()) as MunchiEvent);
        } catch {
          /* ignore a malformed event */
        }
      }
    }
  }
}

// ------------------------------------------------------------------ greetings

export const PAGE_NAMES: Record<string, string> = {
  "/": "Home",
  "/discover": "24/7 Discover",
  "/crave-ai": "Crave AI",
  "/crave-ai/agents": "the agent workspace",
  "/food-dna": "Food DNA",
  "/pocket": "Pocket",
  "/nutrilens": "NutriLens",
  "/last-call": "Last Call",
  "/experiences": "Experiences",
  "/orders": "Plans & saved",
  "/profile": "your Profile",
  "/admin/intelligence": "the Intelligence dashboard",
};

export function pageKey(path: string): string {
  if (PAGE_NAMES[path]) return path;
  const match = Object.keys(PAGE_NAMES)
    .filter((p) => p !== "/" && path.startsWith(p + "/"))
    .sort((a, b) => b.length - a.length)[0];
  return match ?? path;
}

const PAGE_LINES: Record<string, string[]> = {
  "/": ["Welcome home! Your picks change with the time of day. Fancy a peek?", "Home sweet home… and home sweet *treats*. Want the grand tour?"],
  "/discover": ["Ooh, 24/7 Discover! Let's see what's open right now. 👀", "Hungry hunting? I know which kitchens are still awake."],
  "/crave-ai": ["Tell Crave AI your craving in plain words. It speaks fluent hungry. 🍜", "Craving something? Describe it and watch the ranking happen."],
  "/crave-ai/agents": ["This is where FoodVerse's food agents work out loud. Nerd-out zone! 🤓"],
  "/food-dna": ["Food DNA time! Your taste profile powers every recommendation. 🧬", "Spice lover or sweet tooth? Food DNA remembers so I don't have to."],
  "/pocket": ["Pocket keeps your food budget honest. My wallet is mostly crumbs. 💸", "Budget check! Pocket shows where the month is heading."],
  "/nutrilens": ["NutriLens compares dishes side by side. Protein vs paratha, round one! 🥊"],
  "/last-call": ["Last Call: surplus food at a discount before closing. Saving food *and* rupees! ♻️"],
  "/experiences": ["Experiences: group food plans and outings. Squad snack goals! 🎉"],
  "/orders": ["Your plans and saved dishes live here. Organised munching!"],
  "/profile": ["Profile settings! Looking sharp. 🍓"],
};

function timeLine(hour: number): string {
  if (hour < 5) return "Up past midnight? Same. Late-night snacks are my love language. 🌙";
  if (hour < 11) return "Good morning! Breakfast is the most important meal, says every dosa ever. ☀️";
  if (hour < 16) return "Good afternoon! Lunch o'clock, my favourite o'clock. 🍛";
  if (hour < 20) return "Good evening! Chai-and-snacks hour has officially begun. ☕";
  return "Evening, night owl! Dinner plans or late-night munchies? 🌙";
}

const pick = <T,>(xs: T[]) => xs[Math.floor(Math.random() * xs.length)];

/** A greeting for this page. First-time visitors get an introduction and a tour offer. */
export function greeting(path: string, firstVisit: boolean, hour = new Date().getHours()): { text: string; offerTour: boolean } {
  if (firstVisit) {
    return { text: "Heyyy! I'm Munchi, your FoodVerse buddy. 🍓 New here? I can show you around in under a minute!", offerTour: true };
  }
  const page = PAGE_LINES[pageKey(path)];
  if (page && Math.random() < 0.7) return { text: pick(page), offerTour: false };
  return { text: timeLine(hour), offerTour: false };
}
