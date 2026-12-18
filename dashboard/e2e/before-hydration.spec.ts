import { expect, test } from "./fixtures";

// The forms with a secret that are in the server's HTML, so a person can submit them before React
// runs. The browser then submits them itself: a GET would put the secret in the URL.
test("a form submitted before hydration keeps its secret out of the URL", async ({ context, watch }) => {
  await context.route("**/_next/static/**/*.js*", () => {}); // never answered: React does not start
  const forms = [
    { path: "/login", fields: { Email: "e2e@example.com", Password: "pw-before-hydration" }, button: "Sign in" },
    { path: "/members", fields: { "Invitation code (whi_...)": "whi_before-hydration" }, button: "Accept invitation" },
  ];
  for (const { path, fields, button } of forms) {
    const page = await context.newPage();
    await page.goto(path, { waitUntil: "commit" });
    for (const [name, value] of Object.entries(fields)) {
      if (name !== "Email") watch.secret(name, value); // checked in every URL when the test ends
      await page.getByLabel(name).or(page.getByPlaceholder(name)).fill(value);
    }
    const submitted = page.waitForRequest((r) => r.isNavigationRequest());
    await page.getByRole("button", { name: button, exact: true }).click({ noWaitAfter: true });
    const request = await submitted;
    expect(request.method()).toBe("POST");
    expect(new URL(request.url()).search).toBe("");
    expect((await request.response())?.status()).toBe(200); // the page again, not an error
  }
});
