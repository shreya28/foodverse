/** Shapes returned by the FoodVerse API. Kept in one place so every module agrees. */

export type Diet = "veg" | "egg" | "non_veg";
export type Slot = "breakfast" | "lunch" | "evening" | "late_night";

export interface Nutrition {
  serving: string;
  calories: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  fibre_g: number;
  ingredients: string[];
  allergens: string[];
  source_type: "estimate" | "verified";
  source_note: string;
}

export interface Deal {
  listing_id: string;
  price: number;
  original_price: number;
  discount_pct: number;
  remaining: number;
  collect_until: string;
  is_open_for_pickup: boolean;
}

export interface Match {
  score: number;
  percent: number | null;
  breakdown: Partial<Record<"preference" | "budget" | "availability" | "nutrition", number>>;
  weights?: Partial<Record<"preference" | "budget" | "availability" | "nutrition", number>>;
  reasons: string[];
  effective_price: number;
}

export interface FoodItem {
  id: string;
  slug: string;
  name: string;
  description: string;
  cuisine: string;
  category: string;
  price: number;
  image_url: string;
  diet: Diet;
  diet_tags: string[];
  flavour_tags: string[];
  spice_level: number;
  prep_minutes: number;
  meal_slots: Slot[];
  demo_rating: number | null;
  is_demo: boolean;
  restaurant: {
    id: string;
    name: string;
    slug: string;
    area: string;
    distance_km: number;
    description?: string;
    cuisines?: string[];
    image_url?: string;
    demo_rating?: number | null;
    status?: string;
    is_open?: boolean;
  };
  availability: { is_open: boolean; label: string; closes_at: string | null; opens_at: string | null; source: string };
  saved: boolean;
  deal: Deal | null;
  match: Match | null;
  nutrition: Nutrition | null;
  recommendation_id?: string;
  feedback?: "up" | "down" | "chosen" | null;
  constraint_warning?: string | null;
  more_from_restaurant?: { id: string; name: string; price: number; image_url: string }[];
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  first_name: string;
  is_demo: boolean;
  /** "admin" only for administrator accounts; the backend enforces it on every admin call. */
  role?: "student" | "admin";
  onboarding_completed: boolean;
  profile: { campus: string; hostel: string | null; department: string | null; year_of_study: number | null };
}

export interface PocketSnapshot {
  month: string | null;
  has_budget: boolean;
  monthly_limit: number;
  weekly_limit: number | null;
  daily_target: number | null;
  spent_month: number;
  spent_week: number;
  spent_today: number;
  remaining_month: number;
  remaining_week: number | null;
  remaining_today: number | null;
  days_left: number;
  daily_average: number;
  safe_daily_spend: number | null;
  used_pct: number;
  alert_threshold_pct: number;
  alerts: { level: "danger" | "warning" | "info"; title: string; message: string }[];
}

export interface Expense {
  id: string;
  amount: number;
  category: ExpenseCategory;
  note: string;
  spent_at: string;
  source: string;
  food_item_id: string | null;
}

export type ExpenseCategory = "meals" | "snacks" | "beverages" | "late_night" | "groceries" | "dining_out" | "last_call" | "experiences";

export interface DataSource {
  mode: "demo" | "mcp";
  label: string;
  note: string;
  servers: string[];
}

export interface DiscoverContext {
  local_time: string;
  iso: string;
  weekday: string;
  slot: Slot;
  slot_label: string;
  open_restaurants: number;
  total_restaurants: number;
}

export interface Dashboard {
  context: DiscoverContext;
  pocket: PocketSnapshot;
  stats: { meals_discovered: number; saved_count: number; personal_match: number; last_call_deals: number };
  top_picks: FoodItem[];
  collections: Record<"popular_near_campus" | "late_night" | "under_100" | "under_150" | "high_protein" | "last_call", FoodItem[]>;
  data_source: DataSource;
}

export interface FoodDna {
  cuisines: string[];
  categories: string[];
  diet_type: "any" | "vegetarian" | "eggetarian" | "vegan" | "jain";
  allergies: string[];
  dislikes: string[];
  spice_level: number;
  budget_min: number;
  budget_max: number;
  meal_slots: Slot[];
  nutrition_priority: "light" | "balanced" | "high_protein" | "indulgent";
  onboarding_completed: boolean;
  updated_at?: string | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  intent?: Record<string, unknown> | null;
  meta?: {
    engine: "llm" | "rule_based";
    ai_notice?: string | null;
    chips: string[];
    pipeline: { considered: number; excluded: Record<string, number>; returned: number };
    context: { slot: string; slot_label: string; local_time: string; nutrition_priority: string; diet_type: string; allergies: string[]; remaining_today: number | null; remaining_month: number | null; has_budget: boolean };
    price_cap: number | null;
    price_cap_source: "request" | "pocket" | "food_dna" | null;
    follow_ups: string[];
    live?: LiveResult | null;
  } | null;
  recommendations?: FoodItem[];
}

/** A dish from Swiggy MCP search. Spice, cuisine, ingredients and nutrition are not provided by Swiggy. */
export interface LiveDish {
  id: string;
  source: "swiggy_live";
  name: string;
  price: number;
  veg: boolean;
  rating: number | null;
  badge: string | null;
  image_url: string | null;
  restaurant: { id: string; name: string; area: string; rating: number | null; rating_count: string | null; distance_km: number | null };
  sponsored: boolean;
  delivery_minutes: number | null;
  delivery_range: string | null;
  why: string[];
  score: number;
}

export interface LiveResult {
  available: boolean;
  queries: string[];
  dishes: LiveDish[];
  considered: number;
  excluded: Record<string, number>;
  reason: string;
  source_note: string;
}

export interface Conversation {
  id: string;
  title: string;
  is_saved: boolean;
  updated_at: string;
  created_at: string;
  preview?: string | null;
}

export interface Listing {
  id: string;
  title: string;
  description: string;
  image_url: string;
  original_price: number;
  discounted_price: number;
  discount_pct: number;
  quantity_total: number;
  remaining: number;
  collect_from: string;
  collect_until: string;
  best_before: string;
  diet: Diet;
  diet_tags: string[];
  state: "collecting" | "upcoming" | "sold_out" | "expired" | "paused" | "withdrawn";
  is_demo: boolean;
  food_item_id: string | null;
  restaurant: { id: string; name: string; area: string; distance_km: number };
  nutrition?: { calories: number; protein_g: number; allergens: string[]; source_type: string };
  my_reserved?: number;
}

export interface Reservation {
  id: string;
  quantity: number;
  unit_price: number;
  total: number;
  savings: number;
  pickup_code: string;
  status: "reserved" | "collected" | "cancelled";
  created_at: string;
  is_demo: boolean;
  listing: { id: string; title: string; image_url: string; restaurant: string; area: string; collect_from: string; collect_until: string };
}

export interface Experience {
  id: string;
  slug: string;
  title: string;
  kind: "group_dining" | "birthday" | "food_trail" | "cuisine_discovery" | "outing";
  occasions: string[];
  cuisine: string;
  summary: string;
  description: string;
  highlights: string[];
  image_url: string;
  venue_name: string;
  area: string;
  price_per_person: number;
  min_group: number;
  max_group: number;
  duration_minutes: number;
  time_slots: string[];
  demo_rating: number | null;
  is_demo: boolean;
  estimated_total?: number;
  fit?: number;
}

export interface Booking {
  id: string;
  reference: string;
  status: "confirmed" | "cancelled";
  group_size: number;
  booking_date: string;
  time_slot: string;
  occasion: string | null;
  notes: string;
  price_per_person: number;
  total: number;
  created_at: string;
  is_demo: boolean;
  experience: { id: string; slug: string; title: string; image_url: string; venue_name: string; area: string };
}
