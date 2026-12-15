import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const inr = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
const inr2 = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 2 });

/** ₹1,650 (Indian digit grouping). */
export const rupees = (n: number | null | undefined, precise = false) => (n == null ? "—" : (precise ? inr2 : inr).format(n));

const inrPaise = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** A shop price as given: ₹70, or ₹112.50 when it has paise (matches the backend's wording). */
export const price = (n: number) => (n % 1 ? inrPaise : inr).format(n);

export const CUISINE_LABELS: Record<string, string> = {
  south_indian: "South Indian",
  north_indian: "North Indian",
  biryani: "Biryani",
  chinese: "Chinese",
  italian: "Italian",
  fast_food: "Fast food",
  healthy: "Healthy",
  desserts: "Desserts",
  beverages: "Beverages",
  street_food: "Street food",
};

export const CATEGORY_LABELS: Record<string, string> = {
  meals: "Meals",
  snacks: "Snacks",
  beverages: "Beverages",
  late_night: "Late night",
  groceries: "Groceries",
  dining_out: "Dining out",
  last_call: "Last Call",
  experiences: "Experiences",
};

export const SLOT_LABELS: Record<string, string> = {
  breakfast: "Breakfast",
  lunch: "Lunch",
  evening: "Evening & dinner",
  late_night: "Late night",
};

export const label = (map: Record<string, string>, key: string) => map[key] ?? key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export function timeLabel(iso: string) {
  return new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit", hour12: true, timeZone: "Asia/Kolkata" });
}

export function dateLabel(iso: string, opts: Intl.DateTimeFormatOptions = { day: "numeric", month: "short" }) {
  return new Date(iso).toLocaleDateString("en-IN", { ...opts, timeZone: "Asia/Kolkata" });
}

export function hhmmTo12(hhmm: string) {
  const [h, m] = hhmm.split(":").map(Number);
  const suffix = h >= 12 ? "PM" : "AM";
  const hour = h % 12 === 0 ? 12 : h % 12;
  return `${hour}:${String(m).padStart(2, "0")} ${suffix}`;
}

export function relativeMinutes(targetIso: string, now = Date.now()) {
  return Math.round((new Date(targetIso).getTime() - now) / 60000);
}

export function durationLabel(minutes: number) {
  if (minutes < 60) return `${minutes} min`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} h ${m} min` : `${h} h`;
}
