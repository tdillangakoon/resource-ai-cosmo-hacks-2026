import type {
  AdminStats, Community, Exchange, ImpactSummary, LearningMetrics, LearningPolicy, Listing, ListingCard,
  ListingCreate, ListingUpdate, Member, Membership, Notification, PhotoListing, Profile, Report, SearchResponse,
  SimulationResult, TokenPair, Wanted,
} from "./types"; // prettier-ignore

export const API_BASE = `${import.meta.env.VITE_API_URL ?? ""}/api/v1`;
const TOKEN_KEY = "resource.tokens";

export class ApiError extends Error {
  constructor(
    public status: number, // 0 = could not reach the server
    public detail: string,
    public retryAfter?: number,
  ) {
    super(detail);
  }
}

export interface Tokens {
  access: string;
  refresh: string;
}

export const tokenStore = {
  get(): Tokens | null {
    try {
      const raw = localStorage.getItem(TOKEN_KEY);
      return raw ? (JSON.parse(raw) as Tokens) : null;
    } catch {
      return null;
    }
  },
  set(t: Tokens) {
    localStorage.setItem(TOKEN_KEY, JSON.stringify(t));
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
  },
};

let refreshing: Promise<boolean> | null = null;

/** One refresh at a time: many requests failing together must not each burn the refresh token. */
function refreshTokens(): Promise<boolean> {
  if (refreshing) return refreshing;
  const current = tokenStore.get();
  if (!current) return Promise.resolve(false);
  refreshing = (async () => {
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ refresh_token: current.refresh }),
      });
      if (!res.ok) throw new Error("refresh rejected");
      const d = (await res.json()) as TokenPair;
      tokenStore.set({ access: d.access_token, refresh: d.refresh_token });
      return true;
    } catch {
      tokenStore.clear();
      window.dispatchEvent(new Event("auth:expired"));
      return false;
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

type Query = Record<string, string | number | boolean | null | undefined>;
interface Opts {
  query?: Query;
  body?: unknown;
  form?: FormData;
  auth?: boolean; // false for login/register: a 401 there is a wrong password, not an expired session
  signal?: AbortSignal;
}

export function buildQuery(query?: Query): string {
  if (!query) return "";
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v === undefined || v === null || v === "") continue;
    p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

function describeDetail(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc: ["body", "title"], msg: "..."}]
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => {
        const field = (d.loc ?? []).filter((x) => x !== "body" && x !== "query").join(".");
        return field ? `${field}: ${d.msg}` : (d.msg ?? "");
      })
      .filter(Boolean)
      .join("; ");
  }
  return fallback;
}

async function toError(res: Response): Promise<ApiError> {
  let detail = res.statusText || "Request failed";
  try {
    detail = describeDetail((await res.json()).detail, detail);
  } catch {
    /* body was not JSON */
  }
  const retry = Number(res.headers.get("retry-after"));
  return new ApiError(res.status, detail, Number.isFinite(retry) && retry > 0 ? retry : undefined);
}

export async function request<T>(method: string, path: string, opts: Opts = {}): Promise<T> {
  const send = () => {
    const headers: Record<string, string> = {};
    const t = tokenStore.get();
    if (t && opts.auth !== false) headers.authorization = `Bearer ${t.access}`;
    let body: BodyInit | undefined;
    if (opts.form) body = opts.form;
    else if (opts.body !== undefined) {
      headers["content-type"] = "application/json";
      body = JSON.stringify(opts.body);
    }
    return fetch(`${API_BASE}${path}${buildQuery(opts.query)}`, { method, headers, body, signal: opts.signal });
  };
  let res: Response;
  try {
    res = await send();
    if (res.status === 401 && opts.auth !== false && tokenStore.get() && (await refreshTokens())) res = await send();
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "Cannot reach the server");
  }
  if (!res.ok) throw await toError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const get = <T>(path: string, query?: Query, signal?: AbortSignal) => request<T>("GET", path, { query, signal });
const post = <T>(path: string, body?: unknown) => request<T>("POST", path, { body });
const patch = <T>(path: string, body: unknown) => request<T>("PATCH", path, { body });
const del = (path: string) => request<void>("DELETE", path);

export const api = {
  auth: {
    register: (b: { email: string; password: string; full_name: string; phone?: string; preferred_language?: string }) =>
      request<TokenPair>("POST", "/auth/register", { body: b, auth: false }),
    login: (b: { email: string; password: string }) => request<TokenPair>("POST", "/auth/login", { body: b, auth: false }),
    me: () => get<Profile>("/users/me"),
    updateProfile: (b: { full_name?: string; phone?: string | null; preferred_language?: string }) =>
      patch<Profile>("/users/me", b),
  },
  communities: {
    list: (q?: { type?: string; q?: string; verified?: boolean; limit?: number; offset?: number }) =>
      get<Community[]>("/communities", q),
    get: (id: string) => get<Community>(`/communities/${id}`),
    create: (b: { name: string; type: "area" | "university"; region?: string; lat?: number; lng?: number; description?: string }) =>
      post<Community>("/communities", b),
    mine: () => get<Membership[]>("/communities/mine"),
    join: (id: string, join_code?: string) => post<Membership>(`/communities/${id}/join`, join_code ? { join_code } : undefined),
    members: (id: string, status: "pending" | "approved" | "rejected") => get<Member[]>(`/communities/${id}/members`, { status }),
    decideMember: (id: string, uid: string, b: { status: "approved" | "rejected"; role?: "member" | "admin" }) =>
      patch<Member>(`/communities/${id}/members/${uid}`, b),
    verify: (id: string, verified: boolean) => patch<Community>(`/communities/${id}/verify`, { verified }),
    listings: (id: string, status: string = "pending") => get<ListingCard[]>(`/communities/${id}/listings`, { status }),
  },
  listings: {
    browse: (q?: { category?: string; type?: string; condition?: string; community_id?: string; limit?: number; offset?: number }) =>
      get<ListingCard[]>("/listings", q),
    mine: (status?: string) => get<ListingCard[]>("/listings/mine", { status }),
    get: (id: string) => get<Listing>(`/listings/${id}`),
    create: (b: ListingCreate) => post<Listing>("/listings", b),
    update: (id: string, b: ListingUpdate) => patch<Listing>(`/listings/${id}`, b),
    remove: (id: string) => del(`/listings/${id}`),
    uploadImage: (id: string, file: Blob, name = "photo.jpg") => {
      const form = new FormData();
      form.append("file", file, name);
      return request<{ id: string; url: string; position: number }>("POST", `/listings/${id}/images`, { form });
    },
    deleteImage: (id: string, imageId: string) => del(`/listings/${id}/images/${imageId}`),
    decide: (id: string, b: { status: "approved" | "rejected"; note?: string }) => patch<Listing>(`/listings/${id}/approval`, b),
    report: (id: string, reason: string) => post<{ ok: boolean }>(`/listings/${id}/report`, { reason }),
  },
  search: (q: {
    q?: string; lat?: number; lng?: number; radius?: number; category?: string; type?: string;
    community_id?: string; urgent?: boolean; limit?: number;
  }, signal?: AbortSignal) => get<SearchResponse>("/search", q, signal), // prettier-ignore
  exchanges: {
    create: (b: { listing_id: string; quantity: number; message?: string; decision_id?: string }) => post<Exchange>("/exchanges", b),
    list: (q?: { role?: string; status?: string }) => get<Exchange[]>("/exchanges", q),
    accept: (id: string) => post<Exchange>(`/exchanges/${id}/accept`),
    reject: (id: string) => post<Exchange>(`/exchanges/${id}/reject`),
    cancel: (id: string) => post<Exchange>(`/exchanges/${id}/cancel`),
    complete: (id: string) => post<Exchange>(`/exchanges/${id}/complete`),
    feedback: (id: string, b: { usefulness: number; would_have_bought?: boolean | null; comment?: string }) =>
      post<Exchange>(`/exchanges/${id}/feedback`, b),
  },
  wanted: {
    list: (q?: { mine?: boolean; community_id?: string }) => get<Wanted[]>("/wanted", q),
    create: (b: { text: string; category?: string; community_id?: string; lat?: number; lng?: number }) => post<Wanted>("/wanted", b),
    close: (id: string) => del(`/wanted/${id}`),
  },
  notifications: {
    list: (q?: { unread_only?: boolean; limit?: number }) => get<Notification[]>("/notifications", q),
    unreadCount: () => get<{ unread: number }>("/notifications/unread-count"),
    read: (id: string) => post<Notification>(`/notifications/${id}/read`),
    readAll: () => post<{ ok: boolean }>("/notifications/read-all"),
  },
  admin: {
    reports: (status = "open") => get<Report[]>("/admin/reports", { status }),
    decideReport: (id: string, b: { status: "dismissed" | "actioned"; note?: string }) => patch<Report>(`/admin/reports/${id}`, b),
    stats: () => get<AdminStats>("/admin/stats"),
  },
  impact: (community_id?: string) => get<ImpactSummary>("/impact/summary", { community_id }),
  learning: {
    metrics: () => get<LearningMetrics>("/learning/metrics"),
    policy: () => get<LearningPolicy>("/learning/policy"),
    simulate: (b?: { n_users?: number; seeds?: number; delay?: number; v?: number }) =>
      request<SimulationResult>("POST", "/learning/simulate", { body: b ?? {} }),
  },
  ai: {
    listingFromPhoto: (file: Blob, note = "") => {
      const form = new FormData();
      form.append("file", file, "photo.jpg");
      form.append("note", note);
      return request<PhotoListing>("POST", "/ai/listing-from-photo", { form });
    },
    translate: (text: string, target: "en" | "si" | "ta") =>
      request<{ translated: boolean; text: string; target: string }>("POST", "/ai/translate", { body: { text, target } }),
  },
};
