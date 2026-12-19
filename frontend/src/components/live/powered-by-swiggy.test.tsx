import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PoweredBySwiggy } from "./powered-by-swiggy";

describe("PoweredBySwiggy (Swiggy brand guidelines)", () => {
  it("shows the exact attribution with the official logo at standard size", () => {
    render(<PoweredBySwiggy />);
    expect(screen.getByText("Powered by Swiggy")).toBeInTheDocument();
    const logo = screen.getByTestId("powered-by-swiggy").querySelector("img")!;
    expect(logo.getAttribute("src")).toContain("swiggy-square.jpg");
    expect(logo).toHaveAttribute("alt", ""); // decorative: the phrase is read once, as text
    expect(logo).toHaveAttribute("width", "32");
    expect(logo.style.borderRadius).toBe("6.4px"); // 20% of the width
  });

  it("never goes below the compact minimum (24 px logo, 14 px text)", () => {
    render(<PoweredBySwiggy compact />);
    const badge = screen.getByTestId("powered-by-swiggy");
    expect(badge.querySelector("img")).toHaveAttribute("width", "24");
    expect(screen.getByText("Powered by Swiggy").style.fontSize).toBe("14px");
  });
});
