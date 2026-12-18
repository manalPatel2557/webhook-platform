import { Api, expect, ready, register, test } from "./fixtures";

test("an inbound source's secret is shown once", async ({ page, watch, baseURL }) => {
  const account = await register(page, watch);
  const api = await Api.as(account, baseURL!);
  const app = (await api.post("/v1/apps", { name: "Shop" })).id;
  await api.post("/v1/event-types", { name: "payment.received" });
  await page.goto(`/apps/${app}`);
  await ready(page, account.email);

  const add = page.getByRole("button", { name: "Add inbound source" });
  const form = page.locator("form", { has: add });
  const row = page.getByRole("row").filter({ hasText: "Payments" });
  await form.locator("input[name=name]").fill("Payments");
  await form.locator("input[name=event_type]").fill("payment.received");
  await add.click();
  await expect(page.locator("p.secret")).toHaveText(/^whsec_.{20,}$/);
  const secret = watch.secret("the inbound secret", await page.locator("p.secret").innerText());
  await expect(row).toContainText("/v1/in/");

  await page.reload();
  await ready(page, account.email);
  await expect(row).toContainText("enabled");
  await expect(page.locator("p.secret")).toHaveCount(0);
  expect((await page.content()).includes(secret), "the secret after a reload").toBe(false);
  const listed = JSON.stringify(await api.get(`/v1/apps/${app}/inbound-sources`));
  expect(listed.includes(secret), "the secret in the API's list").toBe(false);
});
