// @vitest-environment node
// Runs the REAL api client against a running backend:  CONTRACT_API_URL=http://localhost:8000 npm test
// Skipped when the variable is not set. Catches any drift between the TypeScript client and the API.
import { beforeAll, describe, expect, it } from "vitest";

const URL_ = process.env.CONTRACT_API_URL;
const store = new Map<string, string>();
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k), clear: () => store.clear() },
  window: { dispatchEvent: () => true },
});

describe.skipIf(!URL_)("API client against the real backend", () => {
  let api: typeof import("./client").api, tokenStore: typeof import("./client").tokenStore, ApiError: typeof import("./client").ApiError;
  const run = Math.random().toString(36).slice(2, 8);
  beforeAll(async () => {
    const original = globalThis.fetch;
    globalThis.fetch = ((input: RequestInfo | URL, init?: RequestInit) => original(String(input).startsWith("/") ? `${URL_}${input}` : input, init)) as typeof fetch;
    ({ api, tokenStore, ApiError } = await import("./client"));
  });

  /** Each test makes its own account: the shared teardown clears storage between tests. */
  async function newSession(label: string) {
    const email = `contract-${label}-${run}@example.com`;
    const t = await api.auth.register({ email, password: "password-123", full_name: "Contract Test" });
    tokenStore.set({ access: t.access_token, refresh: t.refresh_token });
    return email;
  }

  it("registers, reads the profile, and lists public data with the shapes the UI expects", async () => {
    const email = await newSession("a");
    const me = await api.auth.me();
    expect(me).toMatchObject({ email, role: "user", preferred_language: "en" });
    const communities = await api.communities.list({ limit: 5 });
    expect(Array.isArray(communities)).toBe(true);
    expect(communities[0]).toHaveProperty("member_count");
    const impact = await api.impact();
    expect(impact).toHaveProperty("estimated_savings.is_estimate", true);
    expect(Array.isArray(impact.notes)).toBe(true);
    const found = await api.search({ q: "fan", limit: 3 });
    expect(["hybrid", "keyword", "browse"]).toContain(found.mode);
    for (const r of found.results) expect(r.reason.length).toBeGreaterThan(0);
  });

  it("surfaces server validation and permission errors as ApiError with readable text", async () => {
    await newSession("b");
    await expect(api.communities.create({ name: "x", type: "area" })).rejects.toMatchObject({ status: 422 });
    await expect(api.learning.metrics()).rejects.toMatchObject({ status: 403 });
    const err = await api.listings.get("00000000-0000-0000-0000-000000000000").catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(404);
  });

  it("a refresh token really refreshes", async () => {
    await newSession("c");
    const before = tokenStore.get()!;
    tokenStore.set({ access: "garbage", refresh: before.refresh });
    const me = await api.auth.me(); // 401 -> automatic refresh -> retry
    expect(me.full_name).toBe("Contract Test");
    expect(tokenStore.get()!.access).not.toBe("garbage");
  });
});
