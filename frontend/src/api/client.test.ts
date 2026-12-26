import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, buildQuery, tokenStore } from "./client";

const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("buildQuery", () => {
  it("drops empty values and encodes the rest", () => {
    expect(buildQuery({ q: "desk fan", a: undefined, b: null, c: "", d: 0, e: false })).toBe("?q=desk+fan&d=0&e=false");
    expect(buildQuery({})).toBe("");
    expect(buildQuery(undefined)).toBe("");
  });
});

describe("authentication", () => {
  it("sends the access token as a bearer header", async () => {
    tokenStore.set({ access: "A1", refresh: "R1" });
    fetchMock.mockResolvedValue(json([]));
    await api.listings.mine();
    expect(fetchMock.mock.calls[0][1].headers.authorization).toBe("Bearer A1");
  });

  it("on 401 refreshes once, stores the new tokens and retries the original request", async () => {
    tokenStore.set({ access: "OLD", refresh: "R1" });
    fetchMock
      .mockResolvedValueOnce(json({ detail: "Not authenticated" }, 401))
      .mockResolvedValueOnce(json({ access_token: "NEW", refresh_token: "R2" }))
      .mockResolvedValueOnce(json([{ id: "x" }]));
    const out = await api.listings.mine();
    expect(out).toEqual([{ id: "x" }]);
    expect(tokenStore.get()).toEqual({ access: "NEW", refresh: "R2" });
    expect(fetchMock.mock.calls[1][0]).toContain("/auth/refresh");
    expect(fetchMock.mock.calls[2][1].headers.authorization).toBe("Bearer NEW");
  });

  it("several requests failing together trigger only ONE refresh", async () => {
    tokenStore.set({ access: "OLD", refresh: "R1" });
    let refreshCalls = 0;
    fetchMock.mockImplementation(async (url: string, init: { headers: Record<string, string> }) => {
      if (url.includes("/auth/refresh")) {
        refreshCalls++;
        await new Promise((r) => setTimeout(r, 20));
        return json({ access_token: "NEW", refresh_token: "R2" });
      }
      return init.headers.authorization === "Bearer NEW" ? json([]) : json({ detail: "expired" }, 401);
    });
    await Promise.all([api.listings.mine(), api.exchanges.list(), api.notifications.unreadCount()]);
    expect(refreshCalls).toBe(1);
  });

  it("when refreshing fails it clears the session and announces it", async () => {
    tokenStore.set({ access: "OLD", refresh: "BAD" });
    const expired = vi.fn();
    window.addEventListener("auth:expired", expired);
    fetchMock.mockResolvedValueOnce(json({}, 401)).mockResolvedValueOnce(json({ detail: "bad" }, 401));
    await expect(api.listings.mine()).rejects.toMatchObject({ status: 401 });
    expect(tokenStore.get()).toBeNull();
    expect(expired).toHaveBeenCalledTimes(1);
    window.removeEventListener("auth:expired", expired);
  });

  it("a wrong password (401 on login) is an error, not a reason to refresh", async () => {
    tokenStore.set({ access: "A", refresh: "R" });
    fetchMock.mockResolvedValue(json({ detail: "Invalid email or password" }, 401));
    await expect(api.auth.login({ email: "a@b.com", password: "x" })).rejects.toThrow("Invalid email or password");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][1].headers.authorization).toBeUndefined(); // no token sent to login either
  });
});

describe("errors", () => {
  it("turns FastAPI validation errors into readable text", async () => {
    fetchMock.mockResolvedValue(json({ detail: [{ loc: ["body", "title"], msg: "String should have at least 3 characters" }, { loc: ["body", "lat"], msg: "Input should be valid" }] }, 422));
    await expect(api.communities.list()).rejects.toThrow("title: String should have at least 3 characters; lat: Input should be valid");
  });

  it("keeps Retry-After from rate limiting", async () => {
    fetchMock.mockResolvedValue(json({ detail: "Too many requests, slow down" }, 429, { "retry-after": "42" }));
    const err = await api.communities.list().catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(429);
    expect(err.retryAfter).toBe(42);
  });

  it("reports an unreachable server as status 0", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(api.communities.list()).rejects.toMatchObject({ status: 0 });
  });

  it("returns undefined for 204 No Content", async () => {
    tokenStore.set({ access: "A", refresh: "R" });
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    await expect(api.listings.remove("id")).resolves.toBeUndefined();
  });
});

describe("uploads", () => {
  it("sends multipart without forcing a content-type (the browser adds the boundary)", async () => {
    tokenStore.set({ access: "A", refresh: "R" });
    fetchMock.mockResolvedValue(json({ id: "i", url: "u", position: 0 }));
    await api.listings.uploadImage("L1", new Blob(["x"], { type: "image/jpeg" }));
    const init = fetchMock.mock.calls[0][1];
    expect(init.body).toBeInstanceOf(FormData);
    expect(init.headers["content-type"]).toBeUndefined();
  });
});
