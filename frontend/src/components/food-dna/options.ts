import type { FoodDna, Slot } from "@/lib/types";

/** Allowed values mirror backend/app/api/food_dna.py (Literal types). */
export const CUISINES = [
  { key: "south_indian", label: "South Indian", emoji: "🥞" },
  { key: "north_indian", label: "North Indian", emoji: "🍛" },
  { key: "biryani", label: "Biryani", emoji: "🍚" },
  { key: "chinese", label: "Chinese", emoji: "🥡" },
  { key: "italian", label: "Italian", emoji: "🍕" },
  { key: "fast_food", label: "Fast food", emoji: "🍔" },
  { key: "healthy", label: "Healthy", emoji: "🥗" },
  { key: "desserts", label: "Desserts", emoji: "🍨" },
  { key: "beverages", label: "Beverages", emoji: "🧋" },
  { key: "street_food", label: "Street food", emoji: "🌯" },
] as const;

export const CATEGORIES = [
  { key: "meal", label: "Full meals", description: "Thalis, biryani, rice and curry" },
  { key: "snack", label: "Snacks", description: "Rolls, chaat, fries, momos" },
  { key: "breakfast", label: "Breakfast", description: "Dosa, idli, pongal, omelette" },
  { key: "dessert", label: "Desserts", description: "Something sweet after" },
  { key: "beverage", label: "Beverages", description: "Coffee, juice, shakes" },
] as const;

export const DIETS: { key: FoodDna["diet_type"]; label: string; description: string }[] = [
  { key: "any", label: "No restriction", description: "Veg, egg and non-veg are all fine" },
  { key: "vegetarian", label: "Vegetarian", description: "No meat, fish or egg" },
  { key: "eggetarian", label: "Eggetarian", description: "Vegetarian plus egg" },
  { key: "vegan", label: "Vegan", description: "No animal products, including dairy" },
  { key: "jain", label: "Jain", description: "Vegetarian, no root vegetables" },
];

export const ALLERGENS = [
  { key: "peanut", label: "Peanut" },
  { key: "tree_nut", label: "Tree nuts" },
  { key: "dairy", label: "Dairy" },
  { key: "gluten", label: "Gluten" },
  { key: "egg", label: "Egg" },
  { key: "soy", label: "Soy" },
  { key: "shellfish", label: "Shellfish" },
  { key: "fish", label: "Fish" },
  { key: "sesame", label: "Sesame" },
] as const;

export const COMMON_DISLIKES = ["mushroom", "paneer", "brinjal", "onion", "garlic", "coriander", "bitter gourd", "capsicum"];

export const SPICE_LEVELS = [
  { level: 1, label: "Barely there", description: "Keep it mild, please" },
  { level: 2, label: "Gentle warmth", description: "A little kick is fine" },
  { level: 3, label: "Balanced", description: "Proper home-style spice" },
  { level: 4, label: "Bring the heat", description: "Chettinad and Andhra welcome" },
  { level: 5, label: "Fire", description: "The spicier, the better" },
];

export const SLOTS: { key: Slot; label: string; description: string }[] = [
  { key: "breakfast", label: "Breakfast", description: "6 – 11 AM" },
  { key: "lunch", label: "Lunch", description: "11 AM – 4 PM" },
  { key: "evening", label: "Evening & dinner", description: "4 – 10 PM" },
  { key: "late_night", label: "Late night", description: "After 10 PM" },
];

export const PRIORITIES: { key: FoodDna["nutrition_priority"]; label: string; description: string }[] = [
  { key: "balanced", label: "Balanced", description: "A sensible mix most days" },
  { key: "high_protein", label: "High protein", description: "Gym days and staying full" },
  { key: "light", label: "Light", description: "Lower calories, easy on the stomach" },
  { key: "indulgent", label: "Indulgent", description: "Taste first, no regrets" },
];

export const labelOf = (list: readonly { key: string; label: string }[], key: string) => list.find((x) => x.key === key)?.label ?? key.replace(/_/g, " ");

export const DEFAULT_DNA: FoodDna = {
  cuisines: [],
  categories: [],
  diet_type: "any",
  allergies: [],
  dislikes: [],
  spice_level: 3,
  budget_min: 60,
  budget_max: 180,
  meal_slots: [],
  nutrition_priority: "balanced",
  onboarding_completed: false,
};
