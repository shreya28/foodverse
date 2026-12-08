import { expect, test } from "@playwright/test";

test.describe("central demo flow", () => {
  test("unauthenticated users are sent to login", async ({ page }) => {
    await page.goto("/pocket");
    await expect(page).toHaveURL(/\/login\?next=%2Fpocket/);
    await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  });

  test("demo student asks Crave AI at 11:45 PM and picks a dish", async ({ page }) => {
    // Simulate campus time before the app loads (read-only demo clock).
    await page.addInitScript(() => window.localStorage.setItem("fv-demo-clock", "23:45"));

    await page.goto("/login?next=/crave-ai");
    await page.getByRole("button", { name: "Try the demo student account" }).click();
    await expect(page).toHaveURL(/\/crave-ai/);

    const input = page.getByLabel("Describe your craving");
    await input.fill("I want something spicy, under ₹150, and preferably not too unhealthy.");
    await input.press("Enter");

    const chat = page.getByRole("region", { name: "Crave AI chat" });
    // The reply's wording comes from the LLM when one is configured, so assert on the structured
    // result (intent chips, prices, choice flow) rather than on the exact text.
    await expect(chat.getByText("Spicy", { exact: true }).first()).toBeVisible({ timeout: 45_000 });
    await expect(chat.getByText("Under ₹150", { exact: true }).first()).toBeVisible();

    const choose = chat.getByRole("button", { name: "Choose" });
    await expect(choose.first()).toBeVisible();
    expect(await choose.count()).toBeGreaterThanOrEqual(1);

    // Every price shown on a recommendation is within ₹150.
    const prices = await chat.locator("article .font-display").allInnerTexts();
    for (const p of prices) expect(Number(p.replace(/[^\d]/g, ""))).toBeLessThanOrEqual(150);

    await choose.first().click();
    await page.getByRole("button", { name: "Confirm choice" }).click();
    await expect(chat.getByText("Your pick")).toBeVisible();
  });

  test("every module page renders for the demo student", async ({ page }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Try the demo student account" }).click();
    await expect(page).toHaveURL("/");
    for (const [path, heading] of [
      ["/discover", "What's good right now"],
      ["/food-dna", "Your Food DNA"],
      ["/pocket", "Your food budget"],
      ["/nutrilens", "Compare what you're about to eat"],
      ["/last-call", "Good food, last-minute prices."],
      ["/experiences", "Plans worth leaving the hostel for."],
      ["/orders", "Plans & saved"],
    ] as const) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    }
    await expect(page.getByText(/not an official Swiggy product/)).toBeVisible();
  });
});
