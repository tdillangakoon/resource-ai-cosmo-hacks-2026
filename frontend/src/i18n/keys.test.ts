import { describe, expect, it } from "vitest";
import en from "./locales/en.json";
import si from "./locales/si.json";
import ta from "./locales/ta.json";

type Tree = { [k: string]: string | Tree };
const flat = (d: Tree, pre = ""): [string, string][] =>
  Object.entries(d).flatMap(([k, v]) => (typeof v === "string" ? [[pre + k, v] as [string, string]] : flat(v, `${pre}${k}.`)));
const E = new Map(flat(en as Tree)), S = new Map(flat(si as Tree)), T = new Map(flat(ta as Tree));
const placeholders = (s: string) => [...s.matchAll(/{{(\w+)}}/g)].map((m) => m[1]).sort().join(",");

// Every source file, as text (Vite inlines these at test time)
const sources = import.meta.glob(["../**/*.ts", "../**/*.tsx", "!../**/*.test.*", "!../api/schema.d.ts"], { query: "?raw", import: "default", eager: true }) as Record<string, string>;

describe("translations", () => {
  it("all three languages have exactly the same keys", () => {
    expect([...S.keys()].sort()).toEqual([...E.keys()].sort());
    expect([...T.keys()].sort()).toEqual([...E.keys()].sort());
  });
  it("no empty strings, and placeholders match the English text", () => {
    for (const [k, v] of E) {
      for (const [lang, map] of [["si", S], ["ta", T]] as const) {
        expect(map.get(k)?.trim(), `${lang}.${k} is empty`).toBeTruthy();
        expect(placeholders(map.get(k)!), `${lang}.${k} placeholders`).toBe(placeholders(v));
      }
    }
  });
  it("every key the code asks for exists (no raw keys shown to people)", () => {
    const used = new Set<string>();
    for (const text of Object.values(sources)) for (const m of text.matchAll(/\bt\(\s*"([\w.]+)"/g)) used.add(m[1]);
    const dynamic = [
      ...["appliances", "bags", "bamboo_cane", "banana_fibre", "books", "broken_furniture", "building_materials", "calculators", "clothing", "coconut_husks", "coconut_shells", "computer_accessories", "electronics", "fabric_offcuts", "footwear", "furniture", "glass", "kitchen", "lab", "metal_scraps", "music", "old_tyres", "paddy_straw", "paper_cardboard", "plastics", "sports", "stationery", "tools", "toys", "uniforms", "wood", "other"].map((c) => `category.${c}`),
      ...["new", "good", "fair", "worn"].map((c) => `condition.${c}`),
      ...["donate", "swap", "borrow", "sell"].map((c) => `type.${c}`),
      ...["pending", "approved", "reserved", "completed", "rejected", "deactivated", "accepted", "cancelled"].map((c) => `status.${c}`),
      ...["area", "university", "open"].map((c) => `community.type.${c}`),
      ...[1, 2, 3, 4].flatMap((n) => [`home.step${n}Title`, `home.step${n}Body`]),
      ...["pending", "live", "inProgress", "closed"].map((c) => `myItems.${c}`),
      ...["deactivated", "completed", "reserved"].map((c) => `listing.statusNote.${c}`),
      "requests.noneAsked", "requests.noneIncoming",
      ...["join_request", "membership_approved", "membership_rejected", "listing_pending", "listing_approved", "listing_rejected", "listing_removed", "listing_reported", "exchange_requested", "exchange_accepted", "exchange_rejected", "exchange_cancelled", "exchange_confirm_needed", "exchange_completed", "wanted_match", "report_resolved"].map((c) => `notification.${c}`),
    ];
    dynamic.forEach((k) => used.add(k));
    const missing = [...used].filter((k) => !E.has(k));
    expect(missing).toEqual([]);
    expect(used.size).toBeGreaterThan(200);
  });
  it("uses singular forms where a count can be 1", () => {
    for (const k of ["search.count_one", "impact.exchangesHint_one", "listing.completedBy_one", "errors.rateLimited_one"]) expect(E.has(k)).toBe(true);
  });
});
