import { expect, test, type Browser, type BrowserContext, type Page } from "@playwright/test";
import { deflateSync } from "node:zlib";
import { mkdirSync } from "node:fs";

const RUN = Math.random().toString(36).slice(2, 8);
const SHOTS = process.env.E2E_SHOTS ?? "e2e/screenshots";
mkdirSync(SHOTS, { recursive: true });

/** A real, decodable PNG made in memory (so the test needs no fixture file). */
function png(w = 64, h = 48): Buffer {
  const crc = (buf: Buffer) => {
    let c, crc32 = 0xffffffff;
    for (const b of Array.from(buf)) { c = (crc32 ^ b) & 0xff; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; crc32 = (crc32 >>> 8) ^ c; }
    return (crc32 ^ 0xffffffff) >>> 0;
  };
  const chunk = (type: string, data: Buffer) => {
    const len = Buffer.alloc(4); len.writeUInt32BE(data.length);
    const td = Buffer.concat([Buffer.from(type), data]);
    const c = Buffer.alloc(4); c.writeUInt32BE(crc(td));
    return Buffer.concat([len, td, c]);
  };
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = 2;
  const row = Buffer.concat([Buffer.from([0]), Buffer.alloc(w * 3, 0)]);
  for (let i = 1; i < row.length; i += 3) { row[i] = 30; row[i + 1] = 140; row[i + 2] = 130; }
  const raw = Buffer.concat(Array.from({ length: h }, () => row));
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", ihdr), chunk("IDAT", deflateSync(raw)), chunk("IEND", Buffer.alloc(0))]);
}

async function person(browser: Browser): Promise<{ ctx: BrowserContext; page: Page }> {
  const ctx = await browser.newContext({ geolocation: { latitude: 7.2906, longitude: 80.6337 }, permissions: ["geolocation"], viewport: { width: 1280, height: 800 } });
  return { ctx, page: await ctx.newPage() };
}

async function register(page: Page, name: string, phone?: string) {
  await page.goto("/register");
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Email").fill(`${name.split(" ")[0].toLowerCase()}-${RUN}@example.com`);
  if (phone) await page.getByLabel(/^Phone/).fill(phone);
  await page.getByLabel("Password", { exact: true }).fill("password-123");
  await page.locator("#main").getByRole("button", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/communities$/);
}

test.describe.configure({ mode: "serial" });

const s: { communityId?: string; listingId?: string } = {};
const title = `Quiet desk fan ${RUN}`;

test("signed-out visitors can browse, and private pages send them to log in", async ({ page }) => {
  const crashes: string[] = [];
  page.on("pageerror", (e) => crashes.push(e.message)); // uncaught exceptions (blocked fonts/map tiles are not these)
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Your waste, someone's resource" })).toBeVisible();
  await expect(page.getByText("Newly shared")).toBeVisible();
  const heroButton = page.locator("section").first().getByRole("button", { name: "Search" });
  await expect(heroButton).toBeVisible();
  const [fg, bg] = await heroButton.evaluate((el) => { const c = getComputedStyle(el); return [c.color, c.backgroundColor]; });
  expect(fg, "hero Search button text must differ from its background").not.toBe(bg);
  await page.screenshot({ path: `${SHOTS}/01-home.png`, fullPage: true });

  await page.goto("/browse");
  const cards = page.locator("a[href^='/listings/']");
  await expect(cards.first()).toBeVisible();
  await page.getByLabel("Category").fill("Books");
  await page.getByRole("button", { name: "Books", exact: true }).click();
  await expect(cards.filter({ hasText: "Books" }).first()).toBeVisible();
  await expect(cards.filter({ hasText: "Appliances" })).toHaveCount(0); // the filter really filters

  for (const path of ["/search?q=lamp&near=0", "/communities", "/impact"]) {
    await page.goto(path);
    await expect(page.locator("main")).toBeVisible();
  }
  expect(crashes, "no uncaught JavaScript errors while browsing").toEqual([]);

  await page.goto("/my-items");
  await expect(page).toHaveURL(/\/login\?next=%2Fmy-items/);
  await page.goto("/admin/learning");
  await expect(page).toHaveURL(/\/login/);
});

test("login rejects a wrong password with a clear message", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("nobody@example.com");
  await page.getByLabel("Password").fill("wrong-password");
  await page.locator("#main").getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText("Invalid email or password")).toBeVisible();
});

test("admin creates a community; owner joins and is approved", async ({ browser }) => {
  const admin = await person(browser);
  await register(admin.page, "Amal Admin");
  await admin.page.goto("/communities/new");
  await admin.page.getByLabel("Community name").fill(`E2E Campus ${RUN}`);
  await admin.page.getByRole("button", { name: "Create a community" }).click();
  await expect(admin.page.getByText("You are an admin of this community")).toBeVisible();
  s.communityId = admin.page.url().split("/").pop()!;
  await admin.page.screenshot({ path: `${SHOTS}/02-community-admin.png`, fullPage: true });

  const owner = await person(browser);
  await register(owner.page, "Olivia Owner", "0771234567");
  await owner.page.goto(`/communities/${s.communityId}`);
  await owner.page.getByRole("button", { name: "Request to join" }).click();
  await expect(owner.page.getByText("Pending").first()).toBeVisible();

  await admin.page.goto(`/admin?community=${s.communityId}`);
  await admin.page.getByRole("tab", { name: /Join requests/ }).click();
  await expect(admin.page.getByText("Olivia Owner")).toBeVisible();
  await admin.page.screenshot({ path: `${SHOTS}/03-admin-members.png` });
  await admin.page.getByRole("button", { name: "Approve" }).click();
  await expect(admin.page.getByText("No join requests waiting")).toBeVisible();

  await owner.page.reload();
  await expect(owner.page.getByText("Member", { exact: true })).toBeVisible();
  await admin.ctx.storageState({ path: "e2e/.admin.json" });
  await owner.ctx.storageState({ path: "e2e/.owner.json" });
  await admin.ctx.close();
  await owner.ctx.close();
});

test("owner posts an item with a photo and a map pin; it stays hidden until approved", async ({ browser }) => {
  const ctx = await browser.newContext({ storageState: "e2e/.owner.json", geolocation: { latitude: 7.2906, longitude: 80.6337 }, permissions: ["geolocation"] });
  const page = await ctx.newPage();
  await page.goto("/listings/new");
  // Photo assist without an AI key must degrade to the manual form, not break
  await page.getByTestId("photo-input").setInputFiles({ name: "fan.png", mimeType: "image/png", buffer: png() });
  await page.getByRole("button", { name: "Fill this in from a photo" }).click();
  await expect(page.getByText(/AI suggestions are unavailable right now/)).toBeVisible();

  await page.getByLabel("Title").fill(title);
  await page.getByLabel("Description").fill("Small three-speed desk fan, very quiet.");
  await page.getByLabel("Category", { exact: true }).fill("Appliances");
  await page.getByRole("button", { name: "Appliances", exact: true }).click();
  await page.locator(".leaflet-container").click({ position: { x: 200, y: 120 } });
  await expect(page.getByText(/^\d+\.\d{3}, \d+\.\d{3}$/)).toBeVisible();
  await page.getByLabel(/^Area name/).fill("Kandy");
  await page.screenshot({ path: `${SHOTS}/04-new-listing.png`, fullPage: true });
  await page.getByRole("button", { name: "Submit for approval" }).click();

  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await expect(page.getByText("Waiting for the community admin to approve")).toBeVisible();
  s.listingId = page.url().split("/").pop()!;
  await expect(page.locator("main img").first()).toBeVisible(); // the uploaded photo is attached

  // invisible to the public while pending
  const anon = await browser.newPage();
  await anon.goto(`/listings/${s.listingId}`);
  await expect(anon.getByText("We could not find that.")).toBeVisible();
  await anon.close();
  await ctx.close();
});

test("admin approves the listing; it becomes public and searchable", async ({ browser }) => {
  const ctx = await browser.newContext({ storageState: "e2e/.admin.json" });
  const page = await ctx.newPage();
  await page.goto(`/admin?community=${s.communityId}`);
  await expect(page.getByText(title)).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/05-admin-listings.png` });
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("No listings waiting for review")).toBeVisible();
  await ctx.close();

  const visitor = await browser.newPage();
  await visitor.goto(`/search?q=${RUN}&near=0`);
  const card = visitor.getByRole("link", { name: new RegExp(title) });
  await expect(card).toBeVisible();
  await expect(visitor.getByText(/Smart search is unavailable, showing keyword matches/)).toBeVisible(); // honest fallback notice
  await expect(card.getByText(/Matches your search keywords/)).toBeVisible(); // every result explains itself
  await visitor.screenshot({ path: `${SHOTS}/06-search.png`, fullPage: true });
  await card.click();
  await expect(visitor.getByText("Approved", { exact: true })).toBeVisible();
  await expect(visitor.getByText("Log in to request this item")).toBeVisible();
  await visitor.close();
});

test("a stranger requests it, owner accepts, contact is revealed, both confirm, feedback, impact", async ({ browser }) => {
  const asker = await person(browser);
  await register(asker.page, "Ravi Asker");
  await asker.page.goto(`/listings/${s.listingId}`);
  await asker.page.getByLabel(/^Message to the owner/).fill("Can I collect it on Friday?");
  await asker.page.getByRole("button", { name: "Request this item" }).click();
  await expect(asker.page).toHaveURL(/\/requests$/);
  await expect(asker.page.getByText("Contact details appear after the owner accepts")).toBeVisible();
  await expect(asker.page.getByText("olivia-")).toHaveCount(0); // owner's email is NOT visible yet

  const owner = await browser.newContext({ storageState: "e2e/.owner.json" });
  const op = await owner.newPage();
  await op.goto("/requests");
  await op.getByRole("tab", { name: /People asking me/ }).click();
  await expect(op.getByText("Can I collect it on Friday?")).toBeVisible();
  await op.screenshot({ path: `${SHOTS}/07-owner-requests.png` });
  await op.getByRole("button", { name: "Accept" }).click();
  await expect(op.getByText(`ravi-${RUN}@example.com`)).toBeVisible(); // now revealed to the owner
  await op.getByRole("button", { name: "We have handed it over" }).click();
  await expect(op.getByText("Waiting for the other person to confirm")).toBeVisible();

  await asker.page.goto("/requests");
  await expect(asker.page.getByText(`olivia-${RUN}@example.com`)).toBeVisible(); // revealed to the requester
  await expect(asker.page.getByText("0771234567")).toBeVisible();
  await asker.page.screenshot({ path: `${SHOTS}/08-asker-contact.png` });
  await asker.page.getByRole("button", { name: "We have handed it over" }).click();
  await expect(asker.page.getByText("How useful was it?")).toBeVisible();
  await asker.page.getByRole("radio", { name: "5" }).click();
  await asker.page.getByRole("radio", { name: "Yes" }).click();
  await asker.page.getByRole("button", { name: "Submit" }).click();
  await expect(asker.page.getByText("Thanks for your feedback").first()).toBeVisible();

  // owner got notified along the way
  await op.goto("/notifications");
  await expect(op.getByText(/Exchange completed|requested/).first()).toBeVisible();

  await asker.page.goto("/impact");
  await expect(asker.page.getByText("Items reused").first()).toBeVisible();
  await expect(asker.page.getByTestId("weekly-chart")).toBeVisible();
  await asker.page.screenshot({ path: `${SHOTS}/09-impact.png`, fullPage: true });
  await owner.close();
  await asker.ctx.close();
});

test("the interface switches to Sinhala and Tamil", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Language").selectOption("si");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("භාවිතයට නොගන්නා දේවලට දෙවන ජීවිතයක් දෙන්න");
  await expect(page.locator("html")).toHaveAttribute("lang", "si");
  await page.screenshot({ path: `${SHOTS}/10-sinhala.png` });
  await page.getByLabel(/./).first().selectOption("ta").catch(() => {});
  await page.locator("select").first().selectOption("ta");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("பயன்படுத்தாத பொருட்களுக்கு இரண்டாவது வாழ்வு கொடுங்கள்");
  await page.reload(); // the choice survives a reload
  await expect(page.locator("html")).toHaveAttribute("lang", "ta");
});

test("works on a phone-sized screen", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const page = await ctx.newPage();
  await page.goto("/");
  const signUpHeight = await page.getByRole("button", { name: "Sign up" }).evaluate((el) => el.getBoundingClientRect().height);
  expect(signUpHeight, "the Sign up button must stay on one line").toBeLessThan(40);
  await expect(page.getByRole("button", { name: "Menu" })).toBeVisible();
  await page.getByRole("button", { name: "Menu" }).click();
  await expect(page.getByRole("navigation", { name: "Mobile" }).getByRole("link", { name: "Browse" })).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/11-mobile-menu.png` });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  expect(overflow, "page must not scroll sideways on a phone").toBe(false);
  await page.goto("/browse");
  await page.locator("a[href^='/listings/']").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/12-mobile-listing.png`, fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)).toBe(false);
  await ctx.close();
});
