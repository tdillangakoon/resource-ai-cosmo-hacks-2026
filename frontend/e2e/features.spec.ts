import { expect, test, type APIRequestContext, type Browser, type Page } from "@playwright/test";

const RUN = Math.random().toString(36).slice(2, 8);
const API = "/api/v1";

interface Account { name: string; token: string; refresh: string; id: string }
const auth = (a: Account) => ({ authorization: `Bearer ${a.token}` });

async function signup(request: APIRequestContext, name: string): Promise<Account> {
  const email = `${name.split(" ")[0].toLowerCase()}-${RUN}@example.com`;
  const r = await request.post(`${API}/auth/register`, { data: { email, password: "password-123", full_name: name } });
  expect(r.status()).toBe(201);
  const t = await r.json();
  const me = await (await request.get(`${API}/users/me`, { headers: { authorization: `Bearer ${t.access_token}` } })).json();
  return { name, token: t.access_token, refresh: t.refresh_token, id: me.id };
}

/** A page that is already logged in as `a` (skips the login form; the UI login is covered in flow.spec.ts). */
async function pageAs(browser: Browser, a: Account): Promise<Page> {
  const ctx = await browser.newContext();
  await ctx.addInitScript((tokens) => localStorage.setItem("resource.tokens", tokens), JSON.stringify({ access: a.token, refresh: a.refresh }));
  return ctx.newPage();
}

test.describe.configure({ mode: "serial" });
const w: { admin?: Account; owner?: Account; other?: Account; profile?: Account; community?: string; listingA?: string; listingB?: string; listingC?: string } = {};
const titleA = `Report target ${RUN}`;
const titleB = `Editable lamp ${RUN}`;

test.beforeAll(async ({ request }) => {
  w.admin = await signup(request, "Anil Admin");
  w.owner = await signup(request, "Oshadi Owner");
  w.other = await signup(request, "Rasika Other");
  w.profile = await signup(request, "Priya Profile"); // own account: this test changes the saved language
  const c = await (await request.post(`${API}/communities`, { headers: auth(w.admin), data: { name: `Features Campus ${RUN}`, type: "area" } })).json();
  w.community = c.id;
  for (const u of [w.owner, w.other]) {
    await request.post(`${API}/communities/${c.id}/join`, { headers: auth(u) });
    await request.patch(`${API}/communities/${c.id}/members/${u.id}`, { headers: auth(w.admin), data: { status: "approved" } });
  }
  const make = async (title: string) => {
    const l = await (await request.post(`${API}/listings`, { headers: auth(w.owner!), data: { community_id: c.id, title, description: "A tidy item.", category: "furniture", condition: "good", quantity: 1, listing_type: "donate", area_name: "Kandy" } })).json();
    await request.patch(`${API}/listings/${l.id}/approval`, { headers: auth(w.admin!), data: { status: "approved" } });
    return l.id as string;
  };
  w.listingA = await make(titleA);
  w.listingB = await make(titleB);
  w.listingC = await make(`Translatable shelf ${RUN}`);
});

test("wanted posts: post, see it listed, close it", async ({ browser }) => {
  const page = await pageAs(browser, w.other!);
  await page.goto("/wanted");
  await page.getByLabel(/^I need/).fill(`a reading lamp ${RUN}`);
  await page.locator("#main").getByRole("button", { name: "Post what you need" }).click();
  await expect(page.getByText(`a reading lamp ${RUN}`)).toBeVisible();
  await expect(page.getByText("Posted. We will notify you if a matching item is listed.")).toBeVisible();
  await page.getByRole("button", { name: "I found it" }).first().click();
  await expect(page.getByText(`a reading lamp ${RUN}`)).toHaveCount(0);
  await page.close();
});

test("profile: save phone number and language", async ({ browser }) => {
  const page = await pageAs(browser, w.profile!);
  await page.goto("/profile");
  await page.getByLabel(/^Phone/).fill("0779998888");
  await page.getByLabel("Language").last().selectOption("si");
  await page.getByRole("button", { name: "සුරකින්න" }).or(page.getByRole("button", { name: "Save" })).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "si");
  await page.reload();
  await expect(page.getByLabel(/^දුරකථන/)).toHaveValue("0779998888");
  await page.close();
});

test("editing an approved listing warns, then sends it back for approval", async ({ browser }) => {
  const page = await pageAs(browser, w.owner!);
  await page.goto(`/listings/${w.listingB}/edit`);
  await expect(page.getByText(/sends this listing back for admin approval/)).toBeVisible();
  await page.getByLabel("Title").fill(`${titleB} v2`);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Waiting for the community admin to approve")).toBeVisible();
  await page.goto("/my-items");
  await expect(page.getByRole("heading", { name: /Waiting for approval/ })).toBeVisible();
  await expect(page.getByRole("link", { name: `${titleB} v2` })).toBeVisible();
  await page.close();
});

test("owner declines a request; the requester is told and can see it", async ({ browser }) => {
  const asker = await pageAs(browser, w.other!);
  await asker.goto(`/listings/${w.listingA}`);
  await asker.locator("#main").getByRole("button", { name: "Request this item" }).click();
  await expect(asker).toHaveURL(/\/requests$/);

  const owner = await pageAs(browser, w.owner!);
  await owner.goto("/requests");
  await owner.getByRole("tab", { name: /ඉල්ලන|People asking me/ }).click();
  await owner.getByRole("button", { name: "Decline" }).click();
  await expect(owner.getByText("Rejected", { exact: true }).first()).toBeVisible();

  await asker.goto("/notifications");
  await asker.getByText(/Your request was declined|ඔබේ ඉල්ලීම ප්‍රතික්ෂේප විය/).click();
  await expect(asker).toHaveURL(/\/requests$/);
  await expect(asker.getByText(/Rejected|ප්‍රතික්ෂේප කළා/).first()).toBeVisible();
  await owner.close();
  await asker.close();
});

test("a reported listing is reviewed and removed by the community admin", async ({ browser }) => {
  const reporter = await pageAs(browser, w.other!);
  await reporter.goto(`/listings/${w.listingA}`);
  await reporter.getByRole("button", { name: /Report this listing|වාර්තා කරන්න/ }).click();
  await reporter.getByRole("dialog").getByRole("textbox").fill("Looks like spam");
  await reporter.getByRole("dialog").getByRole("button", { name: /Report this listing|වාර්තා කරන්න/ }).click();
  await expect(reporter.getByText(/Thanks\. The admins will review it\.|ස්තුතියි/)).toBeVisible();

  const admin = await pageAs(browser, w.admin!);
  await admin.goto(`/admin?community=${w.community}`);
  await admin.getByRole("tab", { name: /Reports/ }).click();
  await expect(admin.getByText("Looks like spam")).toBeVisible();
  await admin.screenshot({ path: `${process.env.E2E_SHOTS ?? "e2e/screenshots"}/13-admin-reports.png` });
  await admin.getByRole("button", { name: "Remove listing" }).click();
  await expect(admin.getByText("No open reports")).toBeVisible();

  const visitor = await browser.newPage();
  await visitor.goto(`/listings/${w.listingA}`);
  await expect(visitor.getByText("We could not find that.")).toBeVisible();
  await visitor.close();
  await reporter.close();
  await admin.close();
});

test("translation degrades gracefully when AI is unavailable", async ({ browser }) => {
  const page = await pageAs(browser, w.other!);
  await page.goto(`/listings/${w.listingC}`);
  await page.getByRole("button", { name: /Translate|පරිවර්තනය/ }).click();
  await expect(page.getByText(/Translation is unavailable right now|පරිවර්තනය දැන් ලබා ගත නොහැක/)).toBeVisible();
  await page.close();
});

test("non-admins cannot reach admin pages", async ({ browser }) => {
  const page = await pageAs(browser, w.other!);
  await page.goto("/admin/learning");
  await expect(page).toHaveURL(/\/$/); // bounced home: platform admins only
  await expect(page.getByRole("link", { name: "Admin", exact: true })).toHaveCount(0); // and no Admin link is even shown
  await page.close();
});
