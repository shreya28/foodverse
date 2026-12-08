import { describe, expect, it } from "vitest";
import { durationLabel, hhmmTo12, label, rupees, CUISINE_LABELS } from "./format";

describe("format helpers", () => {
  it("formats rupees with Indian grouping", () => {
    expect(rupees(150)).toBe("₹150");
    expect(rupees(125000)).toBe("₹1,25,000");
    expect(rupees(null)).toBe("—");
  });

  it("converts 24h to 12h time", () => {
    expect(hhmmTo12("23:45")).toBe("11:45 PM");
    expect(hhmmTo12("00:05")).toBe("12:05 AM");
    expect(hhmmTo12("12:00")).toBe("12:00 PM");
  });

  it("labels durations and keys", () => {
    expect(durationLabel(45)).toBe("45 min");
    expect(durationLabel(150)).toBe("2 h 30 min");
    expect(label(CUISINE_LABELS, "south_indian")).toBe("South Indian");
    expect(label({}, "high_protein")).toBe("High Protein");
  });
});
