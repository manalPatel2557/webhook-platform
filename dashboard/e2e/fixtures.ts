// What every flow shares: accounts, the public API for set-up, and `watch`, which checks at the
// end of every test what its browser did (C.8.2, CR-26).
import { randomUUID } from "node:crypto";
import { expect, request, test as base, type BrowserContext, type Page } from "@playwright/test";

/** Answers every webhook with 200: the receiver of tools/load-tests/compose.bench.yml. */
export const RECEIVER = "http://203.0.114.10:9000";
const SESSION_COOKIES = ["wh_access", "wh_refresh", "wh_tenant"];

export type Account = { email: string; password: string; tenant: string };

function decoded(url: string): string {
  try {
    return decodeURIComponent(url);
  } catch {
    return url; // a stray "%": the raw form is searched anyway
  }
}

export class Watch {
  private readonly origin: string;
  private readonly requests: { url: string; type: string }[] = [];
  private readonly errors: { text: string; url: string }[] = [];
  private readonly secrets = new Map<string, string>(); // value -> what it is
  private readonly expected: { status: number; path: string }[] = [];

  constructor(baseURL: string) {
    this.origin = new URL(baseURL).origin;
  }

  follow(context: BrowserContext): void {
    context.on("request", (r) => this.requests.push({ url: r.url(), type: r.resourceType() }));
    context.on("weberror", (e) => this.errors.push({ text: String(e.error()), url: "" }));
    context.on("console", (m) => {
      if (m.type() === "error") this.errors.push({ text: m.text(), url: m.location().url });
    });
  }

  /** This value must not appear in any URL the browser requests. */
  secret(what: string, value: string): string {
    expect(value.length, `${what} is long enough to search for`).toBeGreaterThan(7);
    this.secrets.set(value, what);
    return value;
  }

  /** Chromium logs every 4xx answer as a console error; this one belongs to the test. */
  expectStatus(status: number, path: string): void {
    this.expected.push({ status, path });
  }

  /** After each sign-in: the session is in HttpOnly cookies only. */
  async signedIn(page: Page): Promise<void> {
    const cookies = (await page.context().cookies()).filter((c) => c.name.startsWith("wh_"));
    expect(cookies.map((c) => c.name).sort()).toEqual(SESSION_COOKIES);
    for (const c of cookies) {
      expect({ name: c.name, httpOnly: c.httpOnly, secure: c.secure, sameSite: c.sameSite })
        .toEqual({ name: c.name, httpOnly: true, secure: true, sameSite: "Strict" });
      if (c.name !== "wh_tenant") this.secret(c.name, c.value); // a tenant ID is no secret
    }
    expect(await page.evaluate(() => document.cookie)).toBe("");
  }

  check(): void {
    expect(this.requests.length, "the browser's requests were recorded").toBeGreaterThan(0);
    for (const { url, type } of this.requests) {
      const { origin, pathname, protocol } = new URL(url);
      if (protocol === "data:" || protocol === "blob:") continue;
      for (const [value, what] of this.secrets) {
        const found = url.includes(value) || decoded(url).includes(value);
        expect(found, `${what} in a URL of ${pathname}`).toBe(false);
      }
      expect(origin, "requests stay on the dashboard's origin").toBe(this.origin);
      expect(pathname, "the browser never calls the API itself").not.toMatch(/^\/v1(\/|$)/);
      if (["fetch", "xhr", "eventsource"].includes(type)) {
        // /api/session sets and clears the HttpOnly cookies; everything else is the proxy
        expect(pathname).toMatch(/^\/api\/(proxy\/.+|session$)/);
      }
    }
    const unexpected = this.errors.filter(({ text, url }) => {
      const path = url && new URL(url).pathname;
      if (path === "/favicon.ico") return false; // the browser's own request; there is no icon
      return !this.expected.some((e) => e.path === path && text.includes(`status of ${e.status} `));
    });
    expect(unexpected, "console errors").toEqual([]);
  }
}

export const test = base.extend<{ watch: Watch }>({
  watch: [
    async ({ context, baseURL }, use) => {
      const watch = new Watch(baseURL!);
      watch.follow(context);
      await use(watch);
      watch.check();
    },
    { auto: true },
  ],
});
export { expect };

/** The page is loaded and React runs: the nav asks who is signed in only then. */
export async function ready(page: Page, email: string): Promise<void> {
  await expect(page.locator("nav")).toContainText(email);
}

/** Opens the login page in one mode. A click before React runs does nothing, so it is repeated. */
async function loginForm(page: Page, mode: "login" | "register"): Promise<void> {
  await page.goto("/login");
  const organisation = page.getByLabel("Organisation");
  await expect(async () => {
    await page.getByRole("button", { name: "New here? Register" }).click({ timeout: 1000 });
    await expect(organisation).toBeVisible({ timeout: 1000 });
  }).toPass({ timeout: 15_000 });
  if (mode === "login") {
    await page.getByRole("button", { name: "Have an account? Sign in" }).click();
    await expect(organisation).toBeHidden();
  }
}

async function submit(page: Page, watch: Watch, account: Account, button: string): Promise<void> {
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Password").fill(account.password);
  await page.getByRole("button", { name: button, exact: true }).click();
  await expect(page.getByRole("heading", { name: "Applications", exact: true })).toBeVisible();
  await ready(page, account.email);
  await watch.signedIn(page);
}

/** Registers a new account, with a tenant of its own, through the login page. */
export async function register(page: Page, watch: Watch): Promise<Account> {
  const id = randomUUID();
  const account = {
    email: `e2e-${id}@example.com`,
    password: watch.secret("the password", `pw-${randomUUID()}`),
    tenant: `Tenant ${id.slice(0, 8)}`,
  };
  await loginForm(page, "register");
  await page.getByLabel("Organisation").fill(account.tenant);
  await submit(page, watch, account, "Register");
  return account;
}

export async function signIn(page: Page, watch: Watch, account: Account): Promise<void> {
  await loginForm(page, "login");
  await submit(page, watch, account, "Sign in");
}

export async function signOut(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  const left = (await page.context().cookies()).filter((c) => c.name.startsWith("wh_"));
  expect(left.map((c) => c.name)).toEqual([]);
}

/** The public API, as a customer's program uses it: for set-up and for what a page must match. */
export class Api {
  private constructor(
    private readonly baseURL: string,
    private readonly headers: Record<string, string>,
  ) {}

  /** Signed in to the account's own tenant. */
  static async as(account: Account, baseURL: string): Promise<Api> {
    const { email, password, tenant } = account;
    const found = await new Api(baseURL, {}).post("/v1/auth/login", { email, password });
    const own = found.memberships.find((m: { tenant_name: string }) => m.tenant_name === tenant);
    return new Api(baseURL, {
      authorization: `Bearer ${found.session_token}`,
      "x-tenant-id": own.tenant_id,
    });
  }

  async get(path: string): Promise<any> {
    return this.call("GET", path);
  }

  async post(path: string, data: unknown): Promise<any> {
    return this.call("POST", path, data);
  }

  private async call(method: string, path: string, data?: unknown): Promise<any> {
    const context = await request.newContext({ baseURL: this.baseURL, extraHTTPHeaders: this.headers });
    try {
      const res = await context.fetch(path, { method, data });
      expect(res.ok(), `${method} ${path}: ${res.status()}`).toBe(true);
      return await res.json();
    } finally {
      await context.dispose();
    }
  }
}
