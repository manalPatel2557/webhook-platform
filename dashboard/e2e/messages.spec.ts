import { Api, expect, ready, RECEIVER, register, test } from "./fixtures";

test("a message sent through the API is delivered, shown and replayed", async ({ page, watch, baseURL }) => {
  const account = await register(page, watch);
  const api = await Api.as(account, baseURL!);
  const app = (await api.post("/v1/apps", { name: "Shop" })).id;
  await api.post("/v1/event-types", { name: "invoice.paid" });
  await api.post(`/v1/apps/${app}/endpoints`, { url: `${RECEIVER}/ok`, filters: ["*"] });
  const { id } = await api.post(`/v1/apps/${app}/messages`, { event_type: "invoice.paid", data: { amount: 4200 } });
  const deliveries = async () =>
    (await api.get(`/v1/apps/${app}/messages/${id}`)).deliveries.map((d: { status: string }) => d.status);
  await expect.poll(deliveries, { timeout: 30_000 }).toEqual(["succeeded"]);

  await page.goto(`/apps/${app}`);
  await page.getByRole("link", { name: id }).click();
  await ready(page, account.email);
  await expect(page.getByText(/Status: succeeded/)).toBeVisible();
  await page.getByText("Body", { exact: true }).click();
  await expect(page.locator("pre")).toContainText('"amount": 4200');
  const jobs = page.locator("table").first().locator("tbody tr");
  await expect(jobs).toHaveCount(1);

  await page.getByRole("button", { name: "Replay to every enabled endpoint" }).click();
  await expect(page.getByText("Replay queued for 1 endpoint.")).toBeVisible();
  await expect(jobs).toHaveCount(2);
  await expect.poll(deliveries, { timeout: 30_000 }).toEqual(["succeeded", "succeeded"]);
});
