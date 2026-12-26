import { describe, expect, it } from "vitest";
import { safeNext } from "./Login";
import { notificationTarget } from "./Notifications";

describe("safeNext (open-redirect protection)", () => {
  it("allows same-site paths", () => {
    expect(safeNext("/my-items")).toBe("/my-items");
    expect(safeNext("/listings/abc?x=1")).toBe("/listings/abc?x=1");
  });
  it("rejects anything that could leave the site", () => {
    expect(safeNext("https://evil.example")).toBe("/");
    expect(safeNext("//evil.example")).toBe("/");
    expect(safeNext("javascript:alert(1)")).toBe("/");
    expect(safeNext(null)).toBe("/");
  });
});

describe("notificationTarget", () => {
  const id = "11111111-1111-1111-1111-111111111111";
  it("sends each backend notification type somewhere sensible", () => {
    expect(notificationTarget({ type: "join_request", payload: { community_id: id } })).toBe(`/admin?community=${id}`);
    expect(notificationTarget({ type: "membership_approved", payload: { community_id: id } })).toBe(`/communities/${id}`);
    expect(notificationTarget({ type: "listing_pending", payload: {} })).toBe("/admin");
    expect(notificationTarget({ type: "listing_approved", payload: { listing_id: id } })).toBe(`/listings/${id}`);
    expect(notificationTarget({ type: "wanted_match", payload: { listing_id: id } })).toBe(`/listings/${id}`);
    for (const t of ["exchange_requested", "exchange_accepted", "exchange_rejected", "exchange_cancelled", "exchange_confirm_needed", "exchange_completed"])
      expect(notificationTarget({ type: t, payload: {} })).toBe("/requests");
    expect(notificationTarget({ type: "report_resolved", payload: {} })).toBeNull();
  });
});
