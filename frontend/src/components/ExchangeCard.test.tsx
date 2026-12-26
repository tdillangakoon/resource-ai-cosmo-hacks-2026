import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Exchange } from "../api/types";
import { renderApp } from "../test/utils";
import { ExchangeCard } from "./ExchangeCard";

const base: Exchange = {
  id: "e1", status: "pending", quantity: 1, message: "Friday?", created_at: new Date().toISOString(), completed_at: null,
  my_role: "owner", listing: { id: "l1", title: "Desk fan", image_url: null, area_name: "Kandy" },
  requester: { id: "u2", name: "Ravi" }, owner: { id: "u1", name: "Olivia" },
  owner_confirmed: false, requester_confirmed: false, contact: null, feedback_given: false,
};
const contact = { name: "Olivia", phone: "0771234567", email: "olivia@example.com" };
const has = (name: RegExp | string) => screen.queryByRole("button", { name });

describe("ExchangeCard shows only the actions that are valid", () => {
  it("owner, pending: accept or decline; no contact details", () => {
    renderApp(<ExchangeCard exchange={base} />);
    expect(has("Accept")).toBeTruthy();
    expect(has("Decline")).toBeTruthy();
    expect(has("Cancel request")).toBeNull();
    expect(screen.queryByText("Contact details")).toBeNull();
  });
  it("requester, pending: can only cancel, and is told contact is locked", () => {
    renderApp(<ExchangeCard exchange={{ ...base, my_role: "requester" }} />);
    expect(has("Cancel request")).toBeTruthy();
    expect(has("Accept")).toBeNull();
    expect(screen.getByText(/Contact details appear after the owner accepts/)).toBeInTheDocument();
  });
  it("accepted: contact is shown with tel and mailto links, and handover can be confirmed", () => {
    renderApp(<ExchangeCard exchange={{ ...base, status: "accepted", my_role: "requester", contact }} />);
    expect(screen.getByRole("link", { name: "0771234567" })).toHaveAttribute("href", "tel:0771234567");
    expect(screen.getByRole("link", { name: "olivia@example.com" })).toHaveAttribute("href", "mailto:olivia@example.com");
    expect(has("We have handed it over")).toBeTruthy();
    expect(has("Cancel request")).toBeTruthy();
  });
  it("accepted, my side already confirmed: waits for the other person instead of offering the button again", () => {
    renderApp(<ExchangeCard exchange={{ ...base, status: "accepted", my_role: "owner", owner_confirmed: true, contact }} />);
    expect(has("We have handed it over")).toBeNull();
    expect(screen.getByText("Waiting for the other person to confirm")).toBeInTheDocument();
  });
  it("completed: only the receiver is asked for feedback, and only once", () => {
    const done = { ...base, status: "completed" };
    const { unmount } = renderApp(<ExchangeCard exchange={{ ...done, my_role: "requester" }} />);
    expect(screen.getByText("How useful was it?")).toBeInTheDocument();
    unmount();
    renderApp(<ExchangeCard exchange={{ ...done, my_role: "owner" }} />);
    expect(screen.queryByText("How useful was it?")).toBeNull();
  });
  it("completed with feedback given: no form, a thank-you instead", () => {
    renderApp(<ExchangeCard exchange={{ ...base, status: "completed", my_role: "requester", feedback_given: true }} />);
    expect(screen.queryByText("How useful was it?")).toBeNull();
    expect(screen.getByText("Thanks for your feedback")).toBeInTheDocument();
  });
  it("rejected and cancelled exchanges offer no actions at all", () => {
    for (const status of ["rejected", "cancelled"]) {
      const { unmount } = renderApp(<ExchangeCard exchange={{ ...base, status }} />);
      expect(screen.queryAllByRole("button")).toHaveLength(0);
      unmount();
    }
  });
});
