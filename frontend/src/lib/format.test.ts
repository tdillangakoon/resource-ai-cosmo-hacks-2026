import { describe, expect, it } from "vitest";
import { formatKm, formatMoney, formatPercent, formatRelative, localeFor, roundCoord } from "./format";

describe("format helpers", () => {
  it("rounds coordinates to ~110 m so exact doorsteps are not stored", () => {
    expect(roundCoord(7.290612345)).toBe(7.291);
    expect(roundCoord(80.633749)).toBe(80.634);
  });
  it("shows one decimal for short distances and none for long", () => {
    expect(formatKm(2.14)).toBe("2.1");
    expect(formatKm(94.4)).toBe("94");
  });
  it("falls back to English for unknown languages", () => {
    expect(localeFor("si")).toBe("si-LK");
    expect(localeFor("fr")).toBe("en-GB");
  });
  it("formats money and percentages", () => {
    expect(formatMoney(4500, "LKR", "en")).toMatch(/4,500/);
    expect(formatPercent(0.4, "en")).toBe("40%");
  });
  it("describes time in the chosen language", () => {
    const now = Date.parse("2026-12-24T12:00:00Z");
    expect(formatRelative("2026-12-24T09:00:00Z", "en", now)).toBe("3 hours ago");
    expect(formatRelative("2026-12-23T12:00:00Z", "en", now)).toBe("yesterday");
  });
});
