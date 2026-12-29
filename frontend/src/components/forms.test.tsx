import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { renderApp } from "../test/utils";
import { EMPTY_FORM, validate } from "./ListingForm";
import { RequireAuth } from "./RequireAuth";
import { Route, Routes } from "react-router-dom";

const t = (k: string) => k;
const ok = { ...EMPTY_FORM, community_id: "c1", title: "Desk fan", category: "appliances" };

describe("listing form validation", () => {
  it("accepts a complete donation", () => expect(validate(ok, t)).toEqual({}));
  it("asks for everything that is missing", () => {
    expect(Object.keys(validate(EMPTY_FORM, t)).sort()).toEqual(["category", "community_id", "title"]);
  });
  it("needs a price when selling, but not for other types", () => {
    expect(validate({ ...ok, listing_type: "sell" }, t).unit_price_lkr).toBeTruthy();
    expect(validate({ ...ok, listing_type: "sell", unit_price_lkr: "500" }, t)).toEqual({});
    expect(validate({ ...ok, listing_type: "swap" }, t)).toEqual({});
  });
  it("keeps quantity within 1 to 1000 and whole", () => {
    for (const q of [0, -1, 1001, 1.5]) expect(validate({ ...ok, quantity: q }, t).quantity).toBeTruthy();
    expect(validate({ ...ok, quantity: 1000 }, t)).toEqual({});
  });
  it("rejects a too-short title", () => expect(validate({ ...ok, title: "ab" }, t).title).toBeTruthy());
});

const auth = vi.hoisted(() => ({ value: { user: null as unknown, loading: false, isPlatformAdmin: false } }));
vi.mock("../auth/AuthContext", () => ({ useAuth: () => auth.value }));

function guarded(platformAdmin = false) {
  return (
      <Routes>
        <Route path="/login" element={<p>login page</p>} />
        <Route path="/" element={<p>home page</p>} />
        <Route path="/secret" element={<RequireAuth platformAdmin={platformAdmin}><p>secret page</p></RequireAuth>} />
      </Routes>
  );
}

describe("RequireAuth", () => {
  it("sends signed-out visitors to log in", () => {
    auth.value = { user: null, loading: false, isPlatformAdmin: false };
    renderApp(guarded(), "/secret");
    expect(screen.getByText("login page")).toBeInTheDocument();
  });
  it("waits while the saved session is being restored (no flash of the login page)", () => {
    auth.value = { user: null, loading: true, isPlatformAdmin: false };
    renderApp(guarded(), "/secret");
    expect(screen.queryByText("login page")).toBeNull();
    expect(screen.getByText("Loading…")).toBeInTheDocument();
  });
  it("lets a signed-in person in, but keeps ordinary users out of admin-only pages", () => {
    auth.value = { user: { id: "u" }, loading: false, isPlatformAdmin: false };
    renderApp(guarded(), "/secret");
    expect(screen.getByText("secret page")).toBeInTheDocument();
    renderApp(guarded(true), "/secret");
    expect(screen.getByText("home page")).toBeInTheDocument();
  });
});