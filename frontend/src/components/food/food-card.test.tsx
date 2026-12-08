import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { FoodItem } from "@/lib/types";
import { FoodCard } from "./food-card";

const item: FoodItem = {
  id: "d1",
  slug: "chicken-65",
  name: "Chicken 65 (Half)",
  description: "Crisp, fiery bites.",
  cuisine: "biryani",
  category: "snack",
  price: 129,
  image_url: "https://images.unsplash.com/photo-x",
  diet: "non_veg",
  diet_tags: [],
  flavour_tags: ["spicy"],
  spice_level: 4,
  prep_minutes: 15,
  meal_slots: ["late_night"],
  demo_rating: 4.4,
  is_demo: true,
  restaurant: { id: "r1", name: "Midnight Biryani Co.", slug: "mbc", area: "Kattankulathur", distance_km: 1.1 },
  availability: { is_open: true, label: "Open till 3:00 AM", closes_at: "03:00", opens_at: null, source: "demo" },
  saved: false,
  deal: { listing_id: "l1", price: 99, original_price: 129, discount_pct: 23, remaining: 3, collect_until: "2026-12-08T23:59:00+05:30", is_open_for_pickup: true },
  match: { score: 0.83, percent: 83, breakdown: {}, reasons: ["Properly spicy (4/5)"], effective_price: 99 },
  nutrition: null,
};

function renderCard(onOpen = vi.fn()) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <FoodCard item={item} onOpen={onOpen} />
    </QueryClientProvider>,
  );
  return onOpen;
}

describe("FoodCard", () => {
  it("shows the effective price, the original price and the deal", () => {
    renderCard();
    expect(screen.getByText("₹99")).toBeInTheDocument();
    expect(screen.getByText("₹129")).toBeInTheDocument();
    expect(screen.getByText(/23% off/)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Non-vegetarian" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "83% match" })).toBeInTheDocument();
    expect(screen.getByText("Open till 3:00 AM")).toBeInTheDocument();
  });

  it("labels the rating as demo data and opens details on click", async () => {
    const onOpen = renderCard();
    expect(screen.getByTitle("Demo rating (simulated)")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /View Chicken 65/ }));
    expect(onOpen).toHaveBeenCalledWith("d1");
  });

  it("has an accessible save toggle", () => {
    renderCard();
    const save = screen.getByRole("button", { name: "Save dish" });
    expect(save).toHaveAttribute("aria-pressed", "false");
  });
});
